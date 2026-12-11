'use strict';
const element=id=>document.getElementById(id);
const stateLabels={queued:'Menunggu',playing:'Bermain',completed:'Selesai'};
const phases={unconfigured:'Acara sedang disiapkan',before:'Sampai jumpa di hari acara',day:'Sesi pertama · sebelum 22.00 WIB',night:'Sesi malam · 22.00–24.00 WIB',closed:'Terima kasih sudah bermain'};
let lastSignature='',lastPlayer='',busy=false,hadData=false;
function node(tag,text,className=''){const item=document.createElement(tag);item.textContent=text;item.className=className;return item;}
function render(data){
  element('session-label').textContent=data.phaseLabel||phases[data.phase];
  for(const status of ['queued','playing','completed'])element('count-'+status).textContent=data.counts[status];
  const tickets=data.tickets.filter(ticket=>ticket.status!=='completed');
  const current=tickets.find(ticket=>ticket.status==='playing')||tickets[0];
  const player=current?JSON.stringify(current):'';
  if(player!==lastPlayer||!hadData){
    element('current-player').replaceChildren(node('span',current?(current.status==='playing'?'SEDANG BERMAIN':'BERSIAP BERMAIN'):'SELAMAT DATANG','eyebrow'),node('h2',current?.firstName||'Let the joy begin!',current?.firstName.length>20?'long-name':''),node('p',current?.memberCode||'Menunggu peserta'));
    element('current-player').classList.remove('entering');void element('current-player').offsetWidth;element('current-player').classList.add('entering');lastPlayer=player;
  }
  const signature=JSON.stringify(tickets);
  if(signature!==lastSignature||!hadData){
    element('public-queue').replaceChildren();
    tickets.slice(0,3).forEach((ticket,index)=>{
      const row=node('div','','queue-item'),identity=node('div','','queue-identity');
      identity.append(node('b',ticket.firstName,ticket.firstName.length>20?'long-name':''),node('small',ticket.memberCode));
      row.append(node('span',String(index+1).padStart(2,'0'),'queue-number'),identity,node('span',stateLabels[ticket.status],'ticket-status '+ticket.status));element('public-queue').append(row);
    });
    if(!tickets.length)element('public-queue').append(node('p','Belum ada antrean.','empty'));
    lastSignature=signature;
  }
  hadData=true;
}
async function refresh(){
  if(busy)return;busy=true;
  try{
    const response=await fetch('/api/typhoon',{cache:'no-store',signal:AbortSignal.timeout(10000)});
    if(!response.ok)throw Error();const data=await response.json();
    if(!Array.isArray(data.tickets)||!data.counts||!Object.hasOwn(phases,data.phase))throw Error();
    render(data);element('connection-status').textContent='';element('live-label').textContent='LIVE';
  }catch{element('connection-status').textContent=hadData?'Koneksi terputus · menampilkan data terakhir':'Belum terhubung · mencoba kembali';element('live-label').textContent='OFFLINE';}
  finally{busy=false;}
}
for(let i=0;i<24;i++){const snow=document.createElement('i');snow.style.cssText=`--x:${(i*43.7)%100}%;--size:${2+i%3}px;--duration:${12+i%9}s;--delay:-${i*1.7}s`;element('snow-field').append(snow);}
function toggleMotion(){const paused=document.body.classList.toggle('paused');element('pause-motion').setAttribute('aria-pressed',String(paused));element('pause-motion').textContent=paused?'Putar animasi':'Jeda animasi';}
async function fullScreen(){try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}catch{/* Browser shortcut F11 remains available. */}}
element('screen-controls').hidden=new URLSearchParams(location.search).get('controls')!=='1';
element('pause-motion').addEventListener('click',toggleMotion);element('fullscreen').addEventListener('click',fullScreen);
document.addEventListener('keydown',event=>{if(event.ctrlKey||event.metaKey||event.altKey)return;if(event.key.toLowerCase()==='m')toggleMotion();if(event.key.toLowerCase()==='f')fullScreen();});
document.addEventListener('visibilitychange',()=>{document.body.classList.toggle('tab-hidden',document.hidden);if(!document.hidden)refresh();});
window.addEventListener('online',refresh);refresh();setInterval(()=>{if(!document.hidden)refresh();},3000);
