// Portrait videotron regression: illustration pixels must scale uniformly at any screen ratio.
const {chromium}=require('playwright'),{spawn}=require('child_process');
const fs=require('fs'),os=require('os'),path=require('path'),crypto=require('crypto');
(async()=>{
 const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'joy-portrait-')),port='18670',base='http://127.0.0.1:'+port;
 let server,browser;
 try{
  const password=crypto.randomBytes(20).toString('hex');
  server=spawn(process.env.PYTHON_BIN||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python'),['server.py','--uji-coba','--test-database',path.join(temp,'trial.sqlite3'),'--port',port],{cwd:root,env:{...process.env,ADMIN_PASSWORD:password,DATABASE_PATH:path.join(temp,'production.sqlite3'),COOKIE_SECURE:'0'},stdio:['ignore','pipe','pipe']});
  await new Promise((resolve,reject)=>{server.stdout.once('data',resolve);server.once('error',reject);server.once('exit',()=>reject(Error('Server exited')));});
  browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE||'/usr/bin/chromium'});const context=await browser.newContext(),errors=[];context.on('page',page=>page.on('pageerror',e=>errors.push(e.message)));
  await context.request.post(base+'/api/login',{headers:{'X-Toy-Admin':'1'},data:{password}});await context.request.post(base+'/api/testing/seed',{headers:{'X-Toy-Admin':'1'},data:{}});
  const page=await context.newPage();await page.goto(base+'/?display=screen');await page.bringToFront();await page.waitForFunction(()=>document.querySelectorAll('#rankings tr').length===12);await page.evaluate(()=>document.fonts.ready);
  for(const [width,height] of [[320,568],[390,844],[480,1280],[768,1024],[1080,1350],[1080,1920],[1200,1920],[1440,2560],[2160,3840],[720,2560],[1080,1080],[1280,720],[1920,1080],[3840,2160]]){
   await page.setViewportSize({width,height});await page.waitForFunction(()=>[...document.querySelectorAll('.luxury-frame img')].every(image=>image.complete&&image.naturalWidth&&image.currentSrc.endsWith(innerWidth/innerHeight<=1?'luxury-frame-portrait.png':'luxury-frame-wide.png')));
   const result=await page.evaluate(()=>{
    const box=element=>{const r=element.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom,right:r.right};};
    const frames=[...document.querySelectorAll('.luxury-frame img')].map(e=>{const r=box(e);return {...r,scaleX:r.width/e.naturalWidth,scaleY:r.height/e.naturalHeight,source:e.currentSrc};});
    const ranking=box(document.getElementById('leaderboard-scroll')),header=box(document.querySelector('.display-header')),footer=box(document.querySelector('.festival-footer'));
    const medallions=[...document.querySelectorAll('.rail-medallion')].map(box);
    return {frames,ranking,header,footer,medallions,overflow:document.documentElement.scrollWidth>innerWidth||document.documentElement.scrollHeight>innerHeight+1,clipped:[...document.querySelectorAll('.amount,.code')].some(e=>e.scrollWidth>e.clientWidth+1),columns:getComputedStyle(document.querySelector('.board-grid')).gridTemplateColumns.split(' ').length};
   });
   if(result.overflow||result.clipped)throw Error('Viewport overflow '+width+'x'+height+' '+JSON.stringify(result));
   if(result.frames.some(f=>Math.abs(f.scaleX/f.scaleY-1)>.001))throw Error('Illustration squeezed '+width+'x'+height+' '+JSON.stringify(result.frames));
   if(result.frames.some(f=>!f.source.endsWith(width/height<=1?'luxury-frame-portrait.png':'luxury-frame-wide.png')))throw Error('Wrong orientation asset');
   if(result.medallions.some(e=>Math.abs(e.width-e.height)>1||e.x<0||e.right>width+1))throw Error('Medallion squeezed/clipped');
   if(result.ranking.height<150||result.ranking.bottom>result.footer.y+1||result.header.bottom>result.ranking.y+1)throw Error('Ranking space obstructed '+JSON.stringify(result));
   if(width<=height&&result.columns!==1)throw Error('Portrait ranking not stacked '+width);
   if(width===1080&&height===1920)await page.screenshot({path:path.join(os.tmpdir(),'joy-portrait-videotron.png'),fullPage:true});
   if(width===1080&&height===1350)await page.screenshot({path:path.join(os.tmpdir(),'joy-portrait-4x5.png'),fullPage:true});
   if(width===390)await page.screenshot({path:path.join(os.tmpdir(),'joy-portrait-phone.png'),fullPage:true});
   const qr=await page.locator('.leaderboard-qr').boundingBox();if(qr.y<result.ranking.bottom-1||qr.x<0||qr.x+qr.width>width)throw Error('QR obstructs scores '+width+'x'+height);if(width===390||(width===1080&&height===1920))await page.locator('.qr-paper').screenshot({path:path.join(os.tmpdir(),'joy-qr-scan-'+width+'.png')});console.log('PASS proportional frame and QR',width,height);
  }
  await page.setViewportSize({width:1080,height:1920});await page.waitForTimeout(300);
  await page.keyboard.press('f');await page.waitForFunction(()=>!!document.fullscreenElement);
  if(await page.locator('.luxury-frame img').evaluateAll(nodes=>nodes.some(e=>{const r=e.getBoundingClientRect();return Math.abs((r.width/e.naturalWidth)/(r.height/e.naturalHeight)-1)>.001;})))throw Error('Fullscreen squeezed the frame');
  await page.keyboard.press('f');await page.waitForFunction(()=>!document.fullscreenElement);
  const animated=await page.locator('.rail-medallion').first().evaluate(e=>getComputedStyle(e).rotate);await page.waitForTimeout(180);if(animated===await page.locator('.rail-medallion').first().evaluate(e=>getComputedStyle(e).rotate))throw Error('Medallion motion missing');
  await page.keyboard.press('m');if(await page.locator('.rail-medallion,.rail-lamps i').evaluateAll(nodes=>nodes.some(e=>getComputedStyle(e).animationPlayState!=='paused')))throw Error('Frame ignored pause');await page.keyboard.press('m');
  await page.emulateMedia({reducedMotion:'reduce'});if(await page.locator('.rail-medallion,.rail-lamps i').evaluateAll(nodes=>nodes.some(e=>getComputedStyle(e).animationName!=='none')))throw Error('Frame ignored reduced motion');
  await page.locator('#leaderboard-scroll').evaluate(e=>e.scrollTop=e.scrollHeight);if((await page.locator('#rankings tr:last-child td:first-child').textContent())!=='15')throw Error('Rank 15 lost');
  await page.emulateMedia({reducedMotion:'no-preference'});await page.keyboard.press('m');await page.locator('#leaderboard-scroll').evaluate(e=>e.scrollTop=0);
  await page.screenshot({path:path.join(os.tmpdir(),'joy-portrait-videotron.png'),fullPage:true});
  if(fs.existsSync(path.join(temp,'production.sqlite3')))throw Error('Production touched');if(errors.length)throw Error(errors.join('; '));
  console.log('PASS portrait and landscape aspect ratios, rotation, fullscreen, 15 ranks, protected ranking viewport, lamp/medallion motion, pause and reduced motion.');
 }finally{if(browser)await browser.close();if(server&&server.exitCode===null)await new Promise(resolve=>{server.once('exit',resolve);server.kill();});fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exitCode=1;});
