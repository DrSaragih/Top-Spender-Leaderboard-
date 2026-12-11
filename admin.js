'use strict';
const $ = id => document.getElementById(id);
const rupiah = value => new Intl.NumberFormat('id-ID', {style:'currency',currency:'IDR',maximumFractionDigits:0}).format(value);
const categories={non_jewel:['Non-jewel · F&B/Fashion',50000],jewel:['Jewel · Perhiasan/Jam mewah/Elektronik',500000],fnb:['F&B',50000],fashion:['Fashion',50000],electronics:['Elektronik',500000],jewelry:['Perhiasan',500000],luxury:['Luxury',500000]};
const spendType=category=>['jewel','electronics','jewelry','luxury'].includes(category)?'jewel':categories[category]?'non_jewel':'';
let pending=null,saving=false;
function syncEntryLock(){
  const ticketPending=$('workspace').dataset.ticketPending==='true';
  const locked=saving||pending!==null||ticketPending;
  for(const input of $('purchase-form').querySelectorAll('input,select,.remove-receipt'))input.disabled=locked;
  $('new-member').disabled=locked;$('add-receipt').disabled=locked||receiptRows().length>=3;
  $('save-purchase').disabled=saving||ticketPending;
}
function message(id,text,error=false){$(id).textContent=text;$(id).classList.toggle('error',error);}
function showWorkspace(auth){$('login-panel').hidden=auth;$('workspace').hidden=!auth;document.dispatchEvent(new CustomEvent('workspace-state',{detail:{authenticated:auth}}));}
async function request(path,data){
  const response=await fetch(path,{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(10000),
    ...(data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Toy-Admin':'1'},body:JSON.stringify(data)})});
  const result=await response.json();
  if(!response.ok){if(response.status===401&&path!=='/api/login')showWorkspace(false);const error=new Error(result.error||'Permintaan gagal.');error.status=response.status;throw error;}
  return result;
}
function receiptRows(){return [...$('receipt-rows').querySelectorAll('.receipt-row')];}
function addReceipt(data={}){
  if(receiptRows().length>=3)return;
  const index=receiptRows().length+1,suffix=index===1?'':'-'+crypto.randomUUID().slice(0,8);
  const row=document.createElement('section');row.className='receipt-row';
  row.innerHTML=`<div class="receipt-row-heading"><h3>Struk ${index}</h3>${index>1?'<button type="button" class="text-button remove-receipt">Hapus struk</button>':''}</div>
    <div class="grid field"><div><label for="merchant${suffix}">Tenant / toko</label><input data-field="merchant" id="merchant${suffix}" maxlength="80" required autocomplete="off" placeholder="Nama tenant"></div><div><label for="receipt-number${suffix}">Nomor struk asli</label><input data-field="receiptNumber" id="receipt-number${suffix}" maxlength="80" required autocomplete="off" placeholder="Nomor pada struk"></div></div>
    <fieldset class="jewel-choice"><legend>Jenis belanja</legend><div class="choice-grid"><label><input type="radio" name="jewelry-status${suffix}" value="non_jewel" required><span><b>Non-jewel</b><small>F&B / Fashion · Rp50.000 / poin</small></span></label><label><input type="radio" name="jewelry-status${suffix}" value="jewel" required><span><b>Jewel</b><small>Perhiasan, jam mewah, elektronik · Rp500.000 / poin</small></span></label></div></fieldset>
    <div class="field"><label for="amount${suffix}">Nominal struk (Rp) · min. Rp300.000</label><input data-field="amount" id="amount${suffix}" type="number" inputmode="numeric" min="300000" max="999999999" step="1" required placeholder="500000"></div><p class="receipt-point-hint muted"></p>
    <details class="receipt-time"><summary>Waktu struk otomatis · ubah bila berbeda</summary><label for="purchased-at${suffix}">Waktu belanja asli · WIB</label><input data-field="purchasedAt" id="purchased-at${suffix}" type="datetime-local"><small class="muted">Kosong: memakai waktu server saat disimpan. Cocokkan jam asli, terutama untuk sesi setelah 22.00.</small></details>`;
  for(const field of ['merchant','receiptNumber','amount'])if(data[field]!==undefined)row.querySelector(`[data-field="${field}"]`).value=data[field];
  if(data.purchasedAt)row.querySelector('[data-field="purchasedAt"]').value=new Date(Date.parse(data.purchasedAt)+7*3600000).toISOString().slice(0,16);
  const category=spendType(data.category);if(category)row.querySelector(`input[value="${category}"]`).checked=true;
  row.addEventListener('input',updatePreview);row.addEventListener('change',updatePreview);
  row.querySelector('.remove-receipt')?.addEventListener('click',()=>{row.remove();receiptRows().forEach((item,i)=>item.querySelector('h3').textContent='Struk '+(i+1));syncEntryLock();updatePreview();});
  $('receipt-rows').append(row);syncEntryLock();updatePreview();
}
function readReceipt(row){
  const value=field=>row.querySelector(`[data-field="${field}"]`).value.trim();
  const result={merchant:value('merchant'),receiptNumber:value('receiptNumber'),amount:Number(value('amount')),category:row.querySelector('input[type=radio]:checked')?.value||''};
  if(value('purchasedAt'))result.purchasedAt=value('purchasedAt')+':00+07:00';
  return result;
}
function updatePreview(){
  let total=0,points=0,complete=true;
  for(const row of receiptRows()){
    const receipt=readReceipt(row),rate=categories[receipt.category]?.[1];total+=receipt.amount||0;
    const score=rate&&receipt.amount>=300000?Math.floor(receipt.amount/rate):0;points+=score;
    row.querySelector('.receipt-point-hint').textContent=rate?(receipt.amount<300000?'Minimum Rp300.000 per struk.':score+' poin dari struk ini.'):'Pilih Jewel atau Non-jewel.';
    complete=complete&&!!rate&&receipt.amount>=300000;
  }
  $('amount-preview').textContent=rupiah(total);$('points-preview').textContent=(complete?points+' poin':'Lengkapi jenis dan nominal')+' · '+receiptRows().length+' struk. Poin dihitung per struk.';
  if(!saving)$('save-purchase').textContent=pending?'Periksa ulang penyimpanan':'Simpan '+receiptRows().length+' struk & validasi';
}
$('add-receipt').addEventListener('click',()=>addReceipt());
addReceipt();
async function history() {
  try {
    const data=await request('/api/transactions');
    const fragment=document.createDocumentFragment();
    for(const item of data.transactions){
      const row=document.createElement('tr');
      for(const text of [new Date(item.createdAt).toLocaleString('id-ID'),item.firstName,item.memberCode,spendType(item.category)==='jewel'?'Jewel':categories[item.category]?'Non-jewel':'Belum dikategorikan',categories[item.category]?.[0]||'Belum dikategorikan',item.points===null?'Belum dihitung':item.points+' poin',rupiah(item.amount),item.receiptNumber?`${item.receiptNumber} · ${item.merchant}`:'Belum diverifikasi']){
        const cell=document.createElement('td');cell.textContent=text;row.append(cell);
      }fragment.append(row);
    }
    $('history-body').replaceChildren(fragment);
    message('history-message',data.transactions.length?'':'Belum ada transaksi. Mulai dengan pembelanjaan pertama.');
  }catch(error){message('history-message',error.message,true);}
}
$('login-form').addEventListener('submit',async event=>{
  event.preventDefault();$('login-submit').disabled=true;
  try{await request('/api/login',{password:$('password').value});$('password').value='';message('login-message','');showWorkspace(true);await history();await loadCollection();await loadShare();await loadLegacy();}
  catch(error){message('login-message',error.message,true);}finally{$('login-submit').disabled=false;}
});
$('purchase-form').addEventListener('submit',async event=>{
  event.preventDefault();if(saving)return;
  let data=pending?JSON.parse(pending.signature):{firstName:$('first-name').value.trim(),memberCode:$('member-code').value.trim().toUpperCase(),receipts:receiptRows().map(readReceipt)};
  if(!pending){
    if(!/^\p{L}[\p{L}'-]*$/u.test(data.firstName)){message('save-message','Isi nama depan saja, tanpa spasi.',true);return;}
    if(data.receipts.some(row=>!Number.isSafeInteger(row.amount)||row.amount<300000||row.amount>999999999||!['jewel','non_jewel'].includes(row.category))){message('save-message','Lengkapi semua struk. Minimum Rp300.000 per struk dan pilih Jewel atau Non-jewel.',true);return;}
    pending={signature:JSON.stringify(data),id:crypto.randomUUID()};sessionStorage.setItem('toy-pending',JSON.stringify(pending));
  }
  saving=true;syncEntryLock();message('save-message','Menyimpan dan memeriksa kedua program…');
  try{
    const result=await request(Array.isArray(data.receipts)?'/api/transactions/batch':'/api/transactions',{...data,id:pending.id});
    pending=null;sessionStorage.removeItem('toy-pending');
    message('save-message',`${data.firstName} (${data.memberCode}) tersimpan. ${result.savedCount||1} struk · +${result.transactionPoints} poin · Total ${result.memberPoints} poin.`);
    $('receipt-rows').replaceChildren();addReceipt();$('member-code').value=data.memberCode;$('first-name').value=data.firstName;
    document.dispatchEvent(new CustomEvent('receipt-saved',{detail:{...data,...result}}));await history();
  }catch(error){if([400,409,423].includes(error.status)){pending=null;sessionStorage.removeItem('toy-pending');}message('save-message',error.message+(pending?' Klik periksa ulang; ID yang sama mencegah input ganda.':' Semua data tetap di formulir untuk diperbaiki.'),true);}
  finally{saving=false;syncEntryLock();updatePreview();}
});
$('logout').addEventListener('click',async()=>{if(saving)return;try{await request('/api/logout',{});showWorkspace(false);}catch(error){message('save-message',error.message,true);}});
$('refresh-history').addEventListener('click',history);
(async()=>{
  try{
    const saved=sessionStorage.getItem('toy-pending');
    if(saved){
      pending=JSON.parse(saved);const data=JSON.parse(pending.signature);$('first-name').value=data.firstName;$('member-code').value=data.memberCode;
      $('receipt-rows').replaceChildren();for(const receipt of data.receipts||[data])addReceipt(receipt);
      message('save-message','Input sebelumnya belum terkonfirmasi. Periksa ulang penyimpanan untuk memastikan hasil tanpa duplikasi.');
    }
    syncEntryLock();
    const state=await request('/api/session');showWorkspace(state.authenticated);if(state.authenticated){await history();await loadCollection();await loadShare();await loadLegacy();}
  }catch(error){message('login-message','Tidak dapat terhubung ke server. Muat ulang setelah koneksi pulih.',true);}
})();

function updateCollectionStatus(state){
  $('collection-state').textContent=state.deadline===null?'Pengumpulan terbuka tanpa batas waktu.':state.closed?'Pengumpulan ditutup. Perpanjang waktu untuk menerima struk lagi.':'Pengumpulan terbuka sampai batas waktu yang ditentukan.';
}
async function loadCollection(){
  $('save-timer').disabled=true;
  try{
    const state=await request('/api/collection');
    $('timer-enabled').checked=state.deadline!==null;
    if(state.deadline){
      const offset=Number($('collection-zone').value.slice(1,3))*3600000;
      $('collection-deadline').value=new Date(Date.parse(state.deadline)+offset).toISOString().slice(0,16);
    }
    $('collection-deadline').required=$('timer-enabled').checked;
    updateCollectionStatus(state);$('save-timer').disabled=false;
  }catch(error){message('timer-message','Pengaturan belum dapat dimuat. Masuk kembali atau muat ulang halaman.',true);}
}
$('timer-enabled').addEventListener('change',()=>{$('collection-deadline').required=$('timer-enabled').checked;});
$('timer-form').addEventListener('submit',async event=>{
  event.preventDefault();
  const enabled=$('timer-enabled').checked;
  const raw=$('collection-deadline').value;
  if(enabled&&!raw){message('timer-message','Pilih tanggal dan jam berakhir.',true);return;}
  const deadline=enabled?raw+':00'+$('collection-zone').value:null;
  $('save-timer').disabled=true;
  try{
    const state=await request('/api/collection',{deadline});updateCollectionStatus(state);
    message('timer-message',state.closed?'Batas waktu tersimpan. Pengumpulan ditutup.':'Pengaturan tersimpan. Leaderboard akan memperbarui timer otomatis.');
  }catch(error){message('timer-message',error.message,true);}
  finally{$('save-timer').disabled=false;}
});

async function downloadFile(url, fallback){
  const response=await fetch(url,{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(60000)});
  if(!response.ok){
    if(response.status===401)showWorkspace(false);
    const result=await response.json();throw new Error(result.error||'Unduhan gagal.');
  }
  const blob=await response.blob();
  const filename=/filename="([^"]+)"/.exec(response.headers.get('Content-Disposition')||'')?.[1]||fallback;
  const objectURL=URL.createObjectURL(blob);
  const link=document.createElement('a');link.href=objectURL;link.download=filename;document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(objectURL),30000);
}
for(const button of document.querySelectorAll('[data-export]')){
  button.addEventListener('click',async()=>{
    button.disabled=true;message('export-message','Menyiapkan unduhan seluruh data…');
    try{await downloadFile('/api/export/'+button.dataset.export+'.csv','toy-factory.csv');message('export-message','Unduhan CSV telah disiapkan. Simpan file untuk digunakan kembali.');}
    catch(error){message('export-message',error.message,true);}finally{button.disabled=false;}
  });
}
async function loadShare(){
  try{
    const data=await request('/api/share');$('share-ready').hidden=!data.publicUrl;
    if(!data.publicUrl){message('share-message','Alamat publik belum tersedia. Tetapkan PUBLIC_URL dengan alamat HTTPS hosting. QR akan muncul setelah alamat publik tersedia.');return;}
    $('public-url').value=data.publicUrl;$('screen-link').href=data.screenUrl;$('public-qr').src='/api/share/qr.svg';
    message('share-message','QR mengarah ke leaderboard publik, bukan halaman admin. Uji scan dari HP sebelum dicetak.');
  }catch(error){message('share-message',error.message,true);}
}
$('copy-public').addEventListener('click',async()=>{
  try{await navigator.clipboard.writeText($('public-url').value);message('share-message','Tautan pelanggan berhasil disalin.');}
  catch{ $('public-url').select();message('share-message','Pilih dan salin tautan di kolom di atas.');}
});
$('download-qr').addEventListener('click',async()=>{
  try{await downloadFile('/api/share/qr.svg','toy-factory-qr.svg');}
  catch(error){message('share-message',error.message,true);}
});

async function loadLegacy(){
  try{
    const data=await request('/api/uncategorized');$('legacy-card').hidden=data.count===0;
    $('legacy-count').textContent=`${data.count} transaksi belum dikategorikan. Menampilkan ${data.transactions.length} transaksi terlama; daftar akan diperbarui setelah disimpan.`;
    $('legacy-list').replaceChildren();
    for(const item of data.transactions){
      const row=document.createElement('div');row.className='actions';
      const label=document.createElement('p');label.textContent=`${new Date(item.createdAt).toLocaleString('id-ID')} · ${item.firstName} · ${item.memberCode} · ${rupiah(item.amount)}`;
      const select=document.createElement('select');select.setAttribute('aria-label','Kategori transaksi '+item.id);select.style.cssText='padding:12px;max-width:100%;font:inherit;border:1px solid #b8cad5;border-radius:9px';
      select.append(new Option('Pilih kategori',''));
      for(const [key,[name,rate]] of Object.entries(categories).filter(([key])=>['jewel','non_jewel'].includes(key)))select.append(new Option(`${name} — ${rupiah(rate)} / poin`,key));
      const button=document.createElement('button');button.type='button';button.textContent='Simpan kategori';
      button.addEventListener('click',async()=>{
        if(!select.value){message('legacy-message','Pilih kategori sesuai struk.',true);return;}
        button.disabled=true;
        try{await request('/api/transactions/classify',{id:item.id,category:select.value});message('legacy-message','Kategori tersimpan dan poin dihitung ulang.');await loadLegacy();await history();}
        catch(error){message('legacy-message',error.message,true);button.disabled=false;}
      });row.append(label,select,button);$('legacy-list').append(row);
    }
  }catch(error){message('history-message','Transaksi lama belum dapat diperiksa: '+error.message,true);}
}


$('new-member').addEventListener('click',()=>{
  if(saving||pending||$('workspace').dataset.ticketPending==='true')return;
  $('purchase-form').reset();$('receipt-rows').replaceChildren();addReceipt();$('first-name').readOnly=false;
  message('save-message','');$('member-code').dispatchEvent(new Event('input',{bubbles:true}));$('member-code').focus();
});
