'use strict';
// Slow, reversible scrolling keeps all fifteen ranks visible on a fixed videotron stage.
(()=>{
  const viewport=document.getElementById('leaderboard-scroll'),board=document.querySelector('.board-grid');
  let frame=0,last=0,direction=1,holdUntil=performance.now()+3500,manualUntil=0,position=0;
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const inactive=()=>document.hidden||document.body.classList.contains('paused')||reduce.matches;
  function stop(){if(frame)cancelAnimationFrame(frame);frame=0;last=0;}
  function tick(now){
    frame=0;if(inactive())return;
    const max=Math.max(0,viewport.scrollHeight-viewport.clientHeight);
    viewport.dataset.scrollable=String(max>2);
    if(max<=2){last=0;return;}
    const elapsed=last?Math.min(now-last,80):0;last=now;
    if(now>=holdUntil&&now>=manualUntil){
      position=Math.max(0,Math.min(max,position+direction*elapsed*.024));viewport.scrollTop=position;
      if(direction===1&&viewport.scrollTop>=max-1){direction=-1;holdUntil=now+3500;viewport.dataset.scrollDirection='up';}
      else if(direction===-1&&viewport.scrollTop<=1){direction=1;holdUntil=now+3500;viewport.dataset.scrollDirection='down';}
    }else position=viewport.scrollTop;
    frame=requestAnimationFrame(tick);
  }
  function start(){if(!frame&&!inactive())frame=requestAnimationFrame(tick);}
  function pauseForReading(){manualUntil=performance.now()+8000;position=viewport.scrollTop;last=0;start();}
  viewport.addEventListener('wheel',pauseForReading,{passive:true});viewport.addEventListener('touchstart',pauseForReading,{passive:true});viewport.addEventListener('pointerdown',pauseForReading,{passive:true});
  viewport.addEventListener('keydown',pauseForReading);viewport.addEventListener('focusin',pauseForReading);
  document.addEventListener('visibilitychange',()=>inactive()?stop():start());reduce.addEventListener('change',()=>inactive()?stop():start());
  new MutationObserver(()=>inactive()?stop():start()).observe(document.body,{attributes:true,attributeFilter:['class']});
  const observer=new ResizeObserver(()=>{position=viewport.scrollTop;viewport.dataset.scrollable=String(viewport.scrollHeight>viewport.clientHeight+2);start();});observer.observe(viewport);observer.observe(board);
  new MutationObserver(start).observe(board,{childList:true,subtree:true});window.addEventListener('resize',start);
  viewport.dataset.scrollDirection='down';start();
})();
