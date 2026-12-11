'use strict';
const statusLabels={queued:'Menunggu',playing:'Sedang bermain',completed:'Sudah bermain'};
const phaseLabels={unconfigured:'Aturan Typhoon belum diaktifkan.',before:'Typhoon belum dibuka.',day:'Sesi pertama · sebelum 22.00 WIB',night:'Sesi malam · 22.00–24.00 WIB',closed:'Acara Typhoon sudah berakhir.'};
let programTimer=null,programBusy=false,memberState=null,queueSignature='';
let lookupTimer=null,lookupRequest=0,autoName=false,selectionTouched=false,receiptSignature='',legacySignature='';
let pendingTicket=null,claimBusy=false,memberActionBusy=false;
try{pendingTicket=JSON.parse(sessionStorage.getItem('joy-pending-ticket')||'null');}catch{sessionStorage.removeItem('joy-pending-ticket');}
function textElement(tag,text,className=''){const element=document.createElement(tag);element.textContent=text;element.className=className;return element;}
function wibTime(value){return new Date(value).toLocaleString('id-ID',{timeZone:'Asia/Jakarta',dateStyle:'short',timeStyle:'short'})+' WIB';}
function slotLabel(slot){return slot==='day'?'Sesi pertama':'Sesi malam';}
function selectedMemberCode(){return $('member-code').value.trim().toUpperCase();}
function validMemberCode(code){return /^[A-Z0-9-]{1,24}$/.test(code);}
function setLookupState(state,text,code=selectedMemberCode()){
  $('member-lookup-state').dataset.state=state;$('member-lookup-state').dataset.code=code;$('member-lookup-state').textContent=text;
}
function markMemberUnavailable(text){
  memberState=null;$('claim-typhoon').disabled=true;$('member-game-action').disabled=true;
  $('member-status-badge').textContent='Belum diperiksa';$('member-status-badge').className='status-pill';
  message('typhoon-member-message',text,true);
}
let rulesSaving=false;
const scheduleFields=[['typhoon-start-time','startsAt'],['typhoon-night-time','nightStartsAt'],['typhoon-end-time','endsAt']];
function localInput(value){return new Date(Date.parse(value)+7*3600000).toISOString().slice(0,16);}
function scheduleFor(rules){return {startsAt:rules.startsAt||rules.eventDate+'T00:00:00+07:00',nightStartsAt:rules.nightStartsAt||rules.eventDate+'T22:00:00+07:00',endsAt:rules.endsAt||new Date(Date.parse(rules.eventDate+'T00:00:00Z')+86400000).toISOString().slice(0,10)+'T00:00:00+07:00'};}
function clockText(value){return new Date(value).toLocaleTimeString('id-ID',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});}
function applyRulesLock(locked){
  for(const id of ['typhoon-night-rule','typhoon-late-rule'])$(id).disabled=locked;
  $('save-typhoon-rules').disabled=rulesSaving;
  $('typhoon-rule-status').textContent=locked?'Aktif · jadwal dapat diubah, kuota dikunci':'Aktif · jadwal dan aturan dapat diubah';
}
function renderRules(rules){
  $('typhoon-rule-summary').replaceChildren();
  if(!rules){$('rules-event-date').textContent='Aturan acara belum diaktifkan.';return;}
  const times=scheduleFor(rules),night=clockText(times.nightStartsAt);
  $('rules-event-date').textContent='Mulai '+wibTime(times.startsAt)+' · Selesai '+wibTime(times.endsAt);
  const lines=[
    'Sesi pertama sampai '+night+': maksimal 1 kesempatan per member.',
    'Sesi tambahan mulai '+night+' sampai '+wibTime(times.endsAt)+': 1 kesempatan tambahan, wajib struk berbeda.'+(rules.nightReceiptAfter22?' Belanja wajib sejak sesi tambahan dimulai.':''),
    'Minimum Rp300.000 per struk untuk kedua program. Total Typhoon minimal Rp1.500.000 dari maksimal 3 struk.',
    rules.lateFirstGetsTwo?'Member pertama datang pada sesi tambahan boleh 2 kesempatan, masing-masing dengan struk berbeda.':'Member pertama datang pada sesi tambahan hanya mendapat 1 kesempatan.'
  ];
  $('typhoon-rule-summary').append(...lines.map(line=>textElement('li',line)));
}
async function loadTyphoonRules(){
  try{
    const data=await request('/api/typhoon/rules');renderRules(data.rules);
    if(data.rules){
      $('typhoon-date').value=data.rules.eventDate;$('typhoon-date').dataset.previous=data.rules.eventDate;
      const times=data.schedule||scheduleFor(data.rules);
      for(const [id,key] of scheduleFields)$(id).value=localInput(times[key]);
      for(const [id,key] of [['typhoon-night-rule','nightReceiptAfter22'],['typhoon-late-rule','lateFirstGetsTwo']])$(id).value=String(data.rules[key]);
    }
    if(!data.rules){$('tools-settings').open=true;$('typhoon-settings').open=true;}
    applyRulesLock(data.locked);
  }catch(error){message('typhoon-rules-message',error.message,true);}
}
function shiftScheduleDate(newDate,skipStart=false){
  const oldDate=$('typhoon-date').dataset.previous||$('typhoon-start-time').value.slice(0,10);
  const shift=Date.parse(newDate+'T00:00:00Z')-Date.parse(oldDate+'T00:00:00Z');
  if(Number.isFinite(shift))for(const [id] of scheduleFields){if(skipStart&&id==='typhoon-start-time')continue;if($(id).value)$(id).value=localInput(new Date(Date.parse($(id).value+':00+07:00')+shift).toISOString());}
  $('typhoon-date').value=newDate;$('typhoon-date').dataset.previous=newDate;
}
$('typhoon-date').addEventListener('change',()=>{if($('typhoon-date').value)shiftScheduleDate($('typhoon-date').value);});
$('typhoon-start-time').addEventListener('change',()=>{const date=$('typhoon-start-time').value.slice(0,10);if(date&&date!==$('typhoon-date').value)shiftScheduleDate(date,true);});
$('typhoon-rules-form').addEventListener('submit',async event=>{
  event.preventDefault();rulesSaving=true;$('save-typhoon-rules').disabled=true;
  try{
    const times=Object.fromEntries(scheduleFields.map(([id,key])=>[key,$(id).value+':00+07:00']));
    await request('/api/typhoon/rules',{eventDate:$('typhoon-date').value,...times,
      nightReceiptAfter22:$('typhoon-night-rule').value==='true',allowSmallReceipts:true,lateFirstGetsTwo:$('typhoon-late-rule').value==='true'});
    message('typhoon-rules-message','Jadwal tersimpan. Antrean dan kuota member tetap dipertahankan.');await loadTyphoonRules();await refreshPrograms();
    if(validMemberCode(selectedMemberCode()))await checkTyphoonMember(selectedMemberCode());
  }catch(error){message('typhoon-rules-message',error.message,true);}
  finally{rulesSaving=false;$('save-typhoon-rules').disabled=false;}
});
function renderQueue(container,tickets){
  container.replaceChildren();
  if(!tickets.length){container.append(textElement('p','Belum ada tiket.','muted'));return;}
  for(const ticket of tickets){
    const row=textElement('div','','queue-row');
    const identity=textElement('div','');identity.append(textElement('b',ticket.firstName),textElement('small',ticket.memberCode+' · '+slotLabel(ticket.slot)));
    row.append(identity,textElement('span',statusLabels[ticket.status],'status-pill '+ticket.status));
    if(ticket.status!=='completed'){
      const button=textElement('button',ticket.status==='queued'?'Mulai bermain':'Selesaikan','secondary');button.type='button';
      button.addEventListener('click',async()=>{
        button.disabled=true;
        try{await request('/api/typhoon/status',{id:ticket.id,status:ticket.status==='queued'?'playing':'completed'});queueSignature='';await refreshPrograms();}
        catch(error){message('typhoon-queue-message',error.message,true);button.disabled=false;}
      });row.append(button);
    }
    container.append(row);
  }
}
async function refreshPrograms(){
  if(programBusy||$('workspace').hidden)return;
  programBusy=true;
  try{
    const data=await request('/api/overview');
    for(const [id,value] of [['metric-members',data.memberCount],['metric-receipts',data.receiptCount],['metric-points',data.totalPoints],['metric-queued',data.typhoon.counts.queued],['metric-completed',data.typhoon.counts.playing+' / '+data.typhoon.counts.completed]])$(id).textContent=value;
    $('overview-sync').textContent='Live · '+new Date().toLocaleTimeString('id-ID');renderRules(data.typhoonRules);$('typhoon-server-clock').textContent='Waktu server: '+wibTime(data.typhoon.serverNow)+'. Jadwal mengikuti waktu ini.';
    $('overview-leaders').replaceChildren();
    for(const row of data.topSpender){
      const item=textElement('li','');item.append(textElement('span',row.firstName+' · '+row.memberCode),textElement('b',row.points+' poin'));$('overview-leaders').append(item);
    }
    if(!data.topSpender.length)$('overview-leaders').append(textElement('p','Belum ada poin.','muted'));
    const stable=JSON.stringify([data.typhoon.tickets,data.typhoon.phase]);
    if(stable!==queueSignature){renderQueue($('typhoon-queue'),data.typhoon.tickets);queueSignature=stable;}
    applyRulesLock(data.typhoonRulesLocked);
    if($('test-clock-now')){$('test-clock-now').textContent='Jam uji: '+wibTime(data.typhoon.serverNow);if(!$('test-clock-input').value)$('test-clock-input').value=localInput(data.typhoon.serverNow);}
    message('typhoon-queue-message',data.typhoon.phaseLabel||phaseLabels[data.typhoon.phase]);message('overview-message','');
    const code=selectedMemberCode();if(validMemberCode(code))await checkTyphoonMember(code);
  }catch(error){$('overview-sync').textContent='Koneksi terputus';message('overview-message','Data terakhir tetap ditampilkan. '+error.message,true);}
  finally{programBusy=false;}
}
function updateTyphoonSelection(){
  const ids=[...document.querySelectorAll('#typhoon-receipts input:checked')].map(input=>input.value);
  const total=memberState?memberState.receipts.filter(receipt=>ids.includes(receipt.id)).reduce((sum,receipt)=>sum+receipt.amount,0):0;
  $('typhoon-selection-total').textContent=`${rupiah(total)} · ${ids.length}/3 struk`;
  const canRetry=pendingTicket&&pendingTicket.memberCode===selectedMemberCode();
  $('claim-typhoon').disabled=claimBusy||!(canRetry||(!pendingTicket&&memberState?.memberCode===selectedMemberCode()&&memberState.availableSlot&&ids.length>=1&&ids.length<=3&&total>=1500000));
  $('claim-typhoon').textContent=canRetry?'Periksa ulang tiket yang belum terkonfirmasi':'Masukkan antrean Typhoon';
}
function renderUnverified(receipts){
  $('typhoon-unverified').replaceChildren();
  if(!receipts.length)return;
  const details=document.createElement('details');details.className='field';
  details.append(textElement('summary',`Verifikasi ${receipts.length} struk lama`));
  details.append(textElement('p','Cocokkan dengan struk asli. Verifikasi ini tidak menambah transaksi atau poin.','muted'));
  for(const receipt of receipts){
    const form=document.createElement('form');form.className='verify-form';form.append(textElement('b',rupiah(receipt.amount)+' · '+wibTime(receipt.createdAt)));
    for(const [name,label,type] of [['merchant','Tenant / toko','text'],['receiptNumber','Nomor struk asli','text'],['purchasedAt','Tanggal & waktu belanja WIB','datetime-local']]){
      const wrapper=document.createElement('label');wrapper.textContent=label;const input=document.createElement('input');input.name=name;input.type=type;input.required=true;if(type==='text')input.maxLength=80;wrapper.append(input);form.append(wrapper);
    }
    const button=textElement('button','Verifikasi struk','secondary');form.append(button);
    form.addEventListener('submit',async event=>{
      event.preventDefault();button.disabled=true;
      const code=selectedMemberCode();
      try{await request('/api/transactions/receipt',{id:receipt.id,merchant:form.elements.merchant.value.trim(),receiptNumber:form.elements.receiptNumber.value.trim(),purchasedAt:form.elements.purchasedAt.value+':00+07:00'});await checkTyphoonMember(code);}
      catch(error){message('typhoon-member-message',error.message,true);button.disabled=false;}
    });details.append(form);
  }
  $('typhoon-unverified').append(details);
}
function renderMember(state){
  memberState=state;
  if(state.firstName){$('first-name').value=state.firstName;$('first-name').readOnly=true;autoName=true;}
  else{$('first-name').readOnly=false;}
  setLookupState('ready',state.firstName?'Member terdeteksi. Nama dan riwayat sudah terisi.':'Member baru. Lengkapi nama depan dan struk.',state.memberCode);
  $('member-heading').textContent=state.firstName||'Member baru';$('member-context-code').textContent=state.memberCode;
  $('member-total-points').textContent=state.memberPoints+' poin';$('member-receipt-count').textContent=state.receiptCount+' struk tersimpan';
  const currentSlot=state.phase==='night'?'night':'day';
  const currentTicket=state.tickets.find(ticket=>ticket.slot===currentSlot)||(!state.availableSlot?state.tickets.at(-1):null);
  let badge='Belum memenuhi',tone='',reason='';
  if(!state.configured){badge='Belum aktif';reason='Aktifkan aturan acara terlebih dahulu.';}
  else if(state.phase==='before'||state.phase==='closed'){badge=state.phase==='before'?'Belum dibuka':'Sesi berakhir';reason=state.phaseLabel||phaseLabels[state.phase];}
  else if(!state.availableSlot&&currentTicket){
    badge=statusLabels[currentTicket.status];tone=currentTicket.status;
    reason=currentTicket.status==='queued'?'Sudah masuk antrean. Kuota sesi ini sudah digunakan.':currentTicket.status==='playing'?'Member sedang bermain. Kuota sesi ini sudah digunakan.':'Member sudah bermain pada sesi ini. Kuota sesi ini sudah digunakan.';
  }else if(state.eligible){badge='Bisa ikut Typhoon';tone='eligible';reason='Memenuhi syarat Rp1.500.000 dari maksimal 3 struk. Siap masuk antrean.';}
  else if(!state.firstName)reason='Belum ada pembelanjaan. Simpan struk untuk memeriksa kedua program.';
  else reason='Belum cukup untuk '+(state.phase==='night'?'sesi malam':'sesi pertama')+'. Masih perlu '+rupiah(Math.max(0,1500000-state.bestTotal))+' dari maksimal 3 struk yang memenuhi syarat.';
  $('claim-typhoon').hidden=!state.availableSlot&&!pendingTicket;
  $('member-game-action').hidden=!currentTicket||!['queued','playing'].includes(currentTicket.status);
  $('member-game-action').textContent=currentTicket?.status==='queued'?'Mulai bermain':'Selesaikan permainan';
  $('member-game-action').disabled=memberActionBusy;
  $('member-status-badge').textContent=badge;$('member-status-badge').className='status-pill '+tone;
  message('typhoon-eligibility',reason);
  $('typhoon-member-tickets').replaceChildren(...state.tickets.map(ticket=>textElement('span',slotLabel(ticket.slot)+' · '+statusLabels[ticket.status],'status-pill '+ticket.status)));
  $('typhoon-balance').textContent='Struk tersedia: '+rupiah(state.bestTotal)+' dari maksimal 3 struk terbesar · '+state.receipts.length+' struk belum digunakan.';
  $('typhoon-member-result').hidden=!state.firstName;
  const signature=JSON.stringify([state.memberCode,state.receipts,state.availableSlot]);
  if(signature!==receiptSignature){
    const previous=new Set([...document.querySelectorAll('#typhoon-receipts input:checked')].map(input=>input.value));
    $('typhoon-receipts').replaceChildren();
    for(const receipt of state.receipts){
      const label=textElement('label','','receipt-option');const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.value=receipt.id;
      checkbox.checked=selectionTouched?previous.has(receipt.id):state.suggestedReceiptIds.includes(receipt.id);
      checkbox.addEventListener('change',()=>{selectionTouched=true;updateTyphoonSelection();});
      const detail=textElement('span','');detail.append(textElement('b',rupiah(receipt.amount)+' · '+receipt.merchant),textElement('small',receipt.receiptNumber+' · '+wibTime(receipt.purchasedAt)));
      label.append(checkbox,detail);$('typhoon-receipts').append(label);
    }
    receiptSignature=signature;
  }
  $('receipt-selection').hidden=state.receipts.length===0;
  const legacy=JSON.stringify([state.memberCode,state.unverifiedReceipts]);
  if(legacy!==legacySignature){renderUnverified(state.unverifiedReceipts);legacySignature=legacy;}
  updateTyphoonSelection();message('typhoon-member-message','');
}
async function checkTyphoonMember(code){
  if(!validMemberCode(code)||code!==selectedMemberCode()||$('workspace').hidden)return;
  const sequence=++lookupRequest;
  try{
    const state=await request('/api/typhoon/member?code='+encodeURIComponent(code));
    if(sequence!==lookupRequest||code!==selectedMemberCode()||$('workspace').hidden)return;
    renderMember(state);
  }catch(error){
    if(sequence!==lookupRequest||code!==selectedMemberCode())return;
    setLookupState('error','Riwayat belum dapat diperiksa. Mencoba lagi otomatis.',code);markMemberUnavailable(error.message+' Status bermain belum dapat dipastikan.');
  }
}
function scheduleMemberLookup(){
  clearTimeout(lookupTimer);lookupRequest++;memberState=null;selectionTouched=false;receiptSignature='';legacySignature='';
  $('typhoon-member-result').hidden=true;$('typhoon-member-tickets').replaceChildren();$('claim-typhoon').disabled=true;
  $('member-status-badge').textContent='Belum diperiksa';$('member-status-badge').className='status-pill';
  $('member-total-points').textContent='—';$('member-receipt-count').textContent='Poin dari struk yang sudah tersimpan.';$('typhoon-balance').textContent='';
  for(const id of ['typhoon-member-message','typhoon-claim-message'])message(id,'');
  if(autoName){$('first-name').value='';autoName=false;}$('first-name').readOnly=false;
  const code=selectedMemberCode();$('member-context-code').textContent=code;$('member-heading').textContent=code?'Memeriksa member…':'Belum ada member dipilih';
  if(!validMemberCode(code)){setLookupState(code?'invalid':'empty',code?'Gunakan 1–24 huruf, angka, atau tanda hubung.':'Masukkan member code untuk memeriksa riwayat.');message('typhoon-eligibility','Masukkan member code di formulir.');return;}
  setLookupState('loading','Memeriksa poin dan riwayat Typhoon…',code);message('typhoon-eligibility','Memeriksa riwayat bermain…');
  lookupTimer=setTimeout(()=>checkTyphoonMember(code),350);
}
$('member-code').addEventListener('input',scheduleMemberLookup);
$('member-code').addEventListener('blur',()=>{$('member-code').value=selectedMemberCode();});
$('claim-typhoon').addEventListener('click',async()=>{
  if(claimBusy||!memberState||memberState.memberCode!==selectedMemberCode())return;
  if(pendingTicket&&pendingTicket.memberCode!==selectedMemberCode()){message('typhoon-claim-message','Periksa member '+pendingTicket.memberCode+' untuk memastikan tiket sebelumnya.',true);return;}
  const payload=pendingTicket||{id:crypto.randomUUID(),memberCode:memberState.memberCode,receiptIds:[...document.querySelectorAll('#typhoon-receipts input:checked')].map(input=>input.value)};
  claimBusy=true;pendingTicket=payload;sessionStorage.setItem('joy-pending-ticket',JSON.stringify(payload));$('workspace').dataset.ticketPending='true';syncEntryLock();$('claim-typhoon').disabled=true;
  try{
    await request('/api/typhoon/claim',payload);pendingTicket=null;sessionStorage.removeItem('joy-pending-ticket');selectionTouched=false;
    message('typhoon-claim-message','Tiket terbit. Member sudah masuk antrean; struk dan kuota dikunci.');
    queueSignature='';await refreshPrograms();await loadTyphoonRules();
  }catch(error){
    if([400,409,423].includes(error.status)){pendingTicket=null;sessionStorage.removeItem('joy-pending-ticket');}
    message('typhoon-claim-message',error.message+(pendingTicket?' Klik periksa ulang untuk memastikan tiket tanpa menerbitkan dua kali.':''),true);
    if(!pendingTicket)await checkTyphoonMember(payload.memberCode);
  }finally{claimBusy=false;$('workspace').dataset.ticketPending=String(!!pendingTicket);syncEntryLock();updateTyphoonSelection();}
});
$('member-game-action').addEventListener('click',async()=>{
  if(memberActionBusy||!memberState||memberState.memberCode!==selectedMemberCode())return;
  const slot=memberState.phase==='night'?'night':'day';
  const ticket=memberState.tickets.find(item=>item.slot===slot)||(!memberState.availableSlot?memberState.tickets.at(-1):null);
  if(!ticket||!['queued','playing'].includes(ticket.status))return;
  memberActionBusy=true;$('member-game-action').disabled=true;
  try{await request('/api/typhoon/status',{id:ticket.id,status:ticket.status==='queued'?'playing':'completed'});queueSignature='';await refreshPrograms();}
  catch(error){message('typhoon-member-message',error.message,true);}
  finally{memberActionBusy=false;$('member-game-action').disabled=false;}
});
$('refresh-typhoon').addEventListener('click',()=>{queueSignature='';refreshPrograms();});
document.addEventListener('receipt-saved',async event=>{selectionTouched=false;receiptSignature='';if(event.detail.typhoon&&event.detail.memberCode===selectedMemberCode())renderMember(event.detail.typhoon);await refreshPrograms();});
async function startPrograms(authenticated){
  clearInterval(programTimer);programTimer=null;
  for(const id of ['test-session-day','test-session-night','test-clock-input','set-test-clock'])if($(id))$(id).disabled=!authenticated;
  if(!authenticated){lookupRequest++;memberState=null;$('claim-typhoon').disabled=true;$('member-game-action').disabled=true;return;}
  if(pendingTicket&&!pending){$('member-code').value=pendingTicket.memberCode;}
  $('workspace').dataset.ticketPending=String(!!pendingTicket);syncEntryLock();
  await loadTyphoonRules();await refreshPrograms();
  if(!$('workspace').hidden)programTimer=setInterval(()=>{if(!document.hidden)refreshPrograms();},3000);
}
document.addEventListener('workspace-state',event=>startPrograms(event.detail.authenticated));
if(!$('workspace').hidden)startPrograms(true);

for(const [id,phase] of [['test-session-day','day'],['test-session-night','night']]){
  if(!$(id))continue;
  $(id).addEventListener('click',async()=>{
    $(id).disabled=true;
    try{const clock=await request('/api/testing/session',{phase});$('test-clock-input').value=localInput(clock.serverNow);queueSignature='';await refreshPrograms();await loadCollection();}
    catch(error){message('overview-message',error.message,true);}
    finally{$(id).disabled=false;}
  });
}

if($('set-test-clock'))$('set-test-clock').addEventListener('click',async()=>{
  const value=$('test-clock-input').value;if(!value){message('overview-message','Pilih tanggal dan jam simulasi.',true);return;}
  $('set-test-clock').disabled=true;
  try{await request('/api/testing/session',{serverNow:value+':00+07:00'});queueSignature='';await refreshPrograms();await loadCollection();}
  catch(error){message('overview-message',error.message,true);}
  finally{$('set-test-clock').disabled=false;}
});
