'use strict';
const statusLabels={queued:'Menunggu',playing:'Bermain',completed:'Selesai'};
const phaseLabels={unconfigured:'Aturan Typhoon belum diaktifkan.',before:'Typhoon belum dibuka.',day:'Sesi pertama · sebelum 22.00 WIB',night:'Sesi malam · 22.00–24.00 WIB',closed:'Acara Typhoon sudah berakhir.'};
let programTimer=null,programBusy=false,memberState=null,queueSignature='',lastSavedCode='';
let pendingTicket=null;
try{pendingTicket=JSON.parse(sessionStorage.getItem('joy-pending-ticket')||'null');}catch{sessionStorage.removeItem('joy-pending-ticket');}
function textElement(tag,text,className=''){const element=document.createElement(tag);element.textContent=text;element.className=className;return element;}
function wibTime(value){return new Date(value).toLocaleString('id-ID',{timeZone:'Asia/Jakarta',dateStyle:'short',timeStyle:'short'})+' WIB';}
function slotLabel(slot){return slot==='day'?'Kesempatan pertama':'Kesempatan malam';}

async function loadTyphoonRules(){
  try{
    const data=await request('/api/typhoon/rules');
    if(data.rules){
      $('typhoon-date').value=data.rules.eventDate;
      for(const [id,key] of [['typhoon-night-rule','nightReceiptAfter22'],['typhoon-small-rule','allowSmallReceipts'],['typhoon-late-rule','lateFirstGetsTwo']])$(id).value=String(data.rules[key]);
    }
    $('typhoon-settings').open=!data.rules;
    $('typhoon-rule-status').textContent=data.locked?'Aktif · dikunci setelah tiket pertama':data.rules?'Aktif · dapat diubah sebelum tiket pertama':'Pilih ketiga aturan untuk mulai.';
    for(const element of $('typhoon-rules-form').elements)element.disabled=data.locked;
  }catch(error){message('typhoon-rules-message',error.message,true);}
}
$('typhoon-rules-form').addEventListener('submit',async event=>{
  event.preventDefault();$('save-typhoon-rules').disabled=true;
  try{
    await request('/api/typhoon/rules',{eventDate:$('typhoon-date').value,
      nightReceiptAfter22:$('typhoon-night-rule').value==='true',allowSmallReceipts:$('typhoon-small-rule').value==='true',lateFirstGetsTwo:$('typhoon-late-rule').value==='true'});
    message('typhoon-rules-message','Aturan tersimpan. Sesi mengikuti tanggal dan jam server dalam WIB.');await loadTyphoonRules();await refreshPrograms();
    if(memberState)await checkTyphoonMember(memberState.memberCode);
  }catch(error){message('typhoon-rules-message',error.message,true);$('save-typhoon-rules').disabled=false;}
});

function renderQueue(container,tickets,actions=false){
  container.replaceChildren();
  if(!tickets.length){container.append(textElement('p','Belum ada tiket.','muted'));return;}
  for(const ticket of tickets){
    const row=textElement('div','','queue-row');
    const identity=textElement('div','');identity.append(textElement('b',ticket.firstName),textElement('small',ticket.memberCode+' · '+slotLabel(ticket.slot)));
    row.append(identity,textElement('span',statusLabels[ticket.status],'status-pill '+ticket.status));
    if(actions&&ticket.status!=='completed'){
      const button=textElement('button',ticket.status==='queued'?'Mulai bermain':'Selesaikan','secondary');button.type='button';
      button.addEventListener('click',async()=>{
        button.disabled=true;
        try{await request('/api/typhoon/status',{id:ticket.id,status:ticket.status==='queued'?'playing':'completed'});queueSignature='';await refreshPrograms();if(memberState)await checkTyphoonMember(memberState.memberCode);}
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
    $('overview-sync').textContent='Live · '+new Date().toLocaleTimeString('id-ID');
    $('overview-typhoon-phase').textContent=phaseLabels[data.typhoon.phase];
    $('overview-leaders').replaceChildren();
    for(const row of data.topSpender){
      const item=textElement('li','');item.append(textElement('span',row.firstName+' · '+row.memberCode),textElement('b',row.points+' poin'));$('overview-leaders').append(item);
    }
    if(!data.topSpender.length)$('overview-leaders').append(textElement('p','Belum ada poin.','muted'));
    renderQueue($('overview-queue'),data.typhoon.tickets.filter(ticket=>ticket.status!=='completed').slice(0,5));
    // serverNow changes on every fetch; compare tickets and phase, keeping focused buttons stable.
    const stable=JSON.stringify([data.typhoon.tickets,data.typhoon.phase]);
    if(stable!==queueSignature){renderQueue($('typhoon-queue'),data.typhoon.tickets,true);queueSignature=stable;}
    message('typhoon-queue-message',phaseLabels[data.typhoon.phase]);message('overview-message','');
  }catch(error){$('overview-sync').textContent='Koneksi terputus';message('overview-message','Data terakhir tetap ditampilkan. '+error.message,true);}
  finally{programBusy=false;}
}

function updateTyphoonSelection(){
  const ids=[...document.querySelectorAll('#typhoon-receipts input:checked')].map(input=>input.value);
  const total=memberState?memberState.receipts.filter(receipt=>ids.includes(receipt.id)).reduce((sum,receipt)=>sum+receipt.amount,0):0;
  $('typhoon-selection-total').textContent=`${rupiah(total)} · ${ids.length}/3 struk`;
  $('claim-typhoon').disabled=!pendingTicket&&!(memberState?.availableSlot&&ids.length>=1&&ids.length<=3&&total>=1500000);
  $('claim-typhoon').textContent=pendingTicket?'Periksa ulang tiket yang belum terkonfirmasi':'Terbitkan tiket & masuk antrean';
}
function renderUnverified(receipts){
  $('typhoon-unverified').replaceChildren();
  if(!receipts.length)return;
  const details=document.createElement('details');details.className='field';
  details.append(textElement('summary',`Verifikasi ${receipts.length} struk lama`));
  details.append(textElement('p','Cocokkan dengan struk asli. Verifikasi ini melengkapi identitas struk tanpa menambah transaksi atau poin.','muted'));
  for(const receipt of receipts){
    const form=document.createElement('form');form.className='verify-form';form.append(textElement('b',rupiah(receipt.amount)+' · '+wibTime(receipt.createdAt)));
    for(const [name,label,type] of [['merchant','Tenant / toko','text'],['receiptNumber','Nomor struk asli','text'],['purchasedAt','Tanggal & waktu belanja WIB','datetime-local']]){
      const wrapper=document.createElement('label');wrapper.textContent=label;const input=document.createElement('input');input.name=name;input.type=type;input.required=true;if(type==='text')input.maxLength=80;wrapper.append(input);form.append(wrapper);
    }
    const button=textElement('button','Verifikasi struk','secondary');form.append(button);
    form.addEventListener('submit',async event=>{
      event.preventDefault();button.disabled=true;
      try{await request('/api/transactions/receipt',{id:receipt.id,merchant:form.elements.merchant.value.trim(),receiptNumber:form.elements.receiptNumber.value.trim(),purchasedAt:form.elements.purchasedAt.value+':00+07:00'});await checkTyphoonMember(memberState.memberCode);}
      catch(error){message('typhoon-member-message',error.message,true);button.disabled=false;}
    });details.append(form);
  }
  $('typhoon-unverified').append(details);
}
async function checkTyphoonMember(code){
  $('check-typhoon-member').disabled=true;
  try{
    const state=await request('/api/typhoon/member?code='+encodeURIComponent(code));memberState=state;
    $('typhoon-member-code').value=state.memberCode;$('typhoon-member-result').hidden=false;
    $('typhoon-member-name').textContent=(state.firstName||'Member belum tercatat')+' · '+state.memberCode;
    $('typhoon-member-tickets').replaceChildren(...state.tickets.map(ticket=>textElement('span',slotLabel(ticket.slot)+' · '+statusLabels[ticket.status],'status-pill '+ticket.status)));
    let reason=!state.configured?'Aktifkan aturan acara terlebih dahulu.':!state.firstName?'Simpan struk member ini di tab Input struk.':!state.availableSlot?(phaseLabels[state.phase]+(state.phase==='day'||state.phase==='night'?' · Kuota member pada sesi ini sudah digunakan.':'')):state.eligible?'Memenuhi syarat. Pilih maksimal 3 struk dan terbitkan tiket.':'Belum cukup: total 3 struk terbesar yang tersedia '+rupiah(state.bestTotal)+'.';
    message('typhoon-eligibility',reason);
    $('typhoon-receipts').replaceChildren();
    for(const receipt of state.receipts){
      const label=textElement('label','','receipt-option');const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.value=receipt.id;
      checkbox.checked=state.suggestedReceiptIds.includes(receipt.id);checkbox.addEventListener('change',updateTyphoonSelection);
      const detail=textElement('span','');detail.append(textElement('b',rupiah(receipt.amount)+' · '+receipt.merchant),textElement('small',receipt.receiptNumber+' · '+wibTime(receipt.purchasedAt)));
      label.append(checkbox,detail);$('typhoon-receipts').append(label);
    }
    renderUnverified(state.unverifiedReceipts);updateTyphoonSelection();message('typhoon-member-message','');
  }catch(error){memberState=null;$('typhoon-member-result').hidden=true;message('typhoon-member-message',error.message,true);}
  finally{$('check-typhoon-member').disabled=false;}
}
$('typhoon-member-form').addEventListener('submit',event=>{event.preventDefault();checkTyphoonMember($('typhoon-member-code').value.trim().toUpperCase());});
$('claim-typhoon').addEventListener('click',async()=>{
  if(!memberState)return;
  if(pendingTicket&&pendingTicket.memberCode!==memberState.memberCode){message('typhoon-claim-message','Periksa member '+pendingTicket.memberCode+' untuk memastikan tiket sebelumnya.',true);return;}
  const payload=pendingTicket||{id:crypto.randomUUID(),memberCode:memberState.memberCode,receiptIds:[...document.querySelectorAll('#typhoon-receipts input:checked')].map(input=>input.value)};
  pendingTicket=payload;sessionStorage.setItem('joy-pending-ticket',JSON.stringify(payload));$('claim-typhoon').disabled=true;
  try{
    await request('/api/typhoon/claim',payload);pendingTicket=null;sessionStorage.removeItem('joy-pending-ticket');
    message('typhoon-claim-message','Tiket terbit. Member sudah masuk antrean; struk dan kuota dikunci.');
    queueSignature='';await checkTyphoonMember(payload.memberCode);await refreshPrograms();await loadTyphoonRules();
  }catch(error){
    if([400,409,423].includes(error.status)){pendingTicket=null;sessionStorage.removeItem('joy-pending-ticket');}
    message('typhoon-claim-message',error.message+(pendingTicket?' Klik periksa ulang untuk memastikan tiket tanpa menerbitkan dua kali.':''),true);updateTyphoonSelection();
  }
});
$('refresh-typhoon').addEventListener('click',()=>{queueSignature='';refreshPrograms();if(memberState)checkTyphoonMember(memberState.memberCode);});
$('continue-typhoon').addEventListener('click',()=>{openAdminTab('typhoon');checkTyphoonMember(lastSavedCode);});
document.addEventListener('receipt-saved',async event=>{
  const receipt=event.detail;lastSavedCode=receipt.memberCode;$('member-program-card').hidden=false;
  $('saved-member-name').textContent=receipt.firstName+' · '+receipt.memberCode;
  $('saved-member-points').textContent='Top Spender · '+receipt.memberPoints+' poin';
  try{const state=await request('/api/typhoon/member?code='+encodeURIComponent(receipt.memberCode));$('saved-member-typhoon').textContent=state.eligible?'Typhoon · memenuhi syarat':!state.configured?'Typhoon · aktifkan aturan acara':!state.availableSlot?(state.phase==='day'||state.phase==='night'?'Typhoon · kuota sesi ini sudah digunakan':phaseLabels[state.phase]):'Typhoon · tersedia '+rupiah(state.bestTotal)+' dari maksimal 3 struk';}
  catch{$('saved-member-typhoon').textContent='Status Typhoon belum dapat dimuat. Periksa member sebelum menerbitkan tiket.';}
  await refreshPrograms();
});
async function startPrograms(authenticated){
  clearInterval(programTimer);programTimer=null;
  if(authenticated){await loadTyphoonRules();await refreshPrograms();if(!$('workspace').hidden)programTimer=setInterval(()=>{if(!document.hidden)refreshPrograms();},3000);if(pendingTicket)checkTyphoonMember(pendingTicket.memberCode);}
}
document.addEventListener('workspace-state',event=>startPrograms(event.detail.authenticated));
if(!$('workspace').hidden)startPrograms(true);
