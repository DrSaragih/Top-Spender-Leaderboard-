// Cloud adapter with a real Firestore emulator; no production data or credentials.
const {chromium}=require('playwright'),{spawn}=require('child_process'),path=require('path'),crypto=require('crypto');
(async()=>{
 if(!process.env.FIRESTORE_EMULATOR_HOST)throw Error('FIRESTORE_EMULATOR_HOST required');
 const root=path.resolve(__dirname,'..'),password=crypto.randomBytes(20).toString('hex'),event='browser-'+crypto.randomUUID(),ports=[18680,18681];let browser,servers=[];
 try{
  for(const port of ports){const s=spawn(path.join(root,'.venv/bin/python'),['tools/cloud_local.py'],{cwd:root,env:{...process.env,PORT:String(port),FIREBASE_PROJECT_ID:'demo-joy-cloud',FIREBASE_EVENT_ID:event,ADMIN_PASSWORD:password,ADMIN_SESSION_SECRET:crypto.createHash('sha256').update(password).digest('hex')},stdio:['ignore','pipe','pipe']});servers.push(s);await new Promise((resolve,reject)=>{s.stdout.once('data',resolve);s.once('exit',()=>reject(Error('server exited')));});}
  browser=await chromium.launch({headless:true,executablePath:'/usr/bin/chromium'});const context=await browser.newContext(),errors=[];context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
  const admin=await context.newPage();await admin.goto('http://127.0.0.1:18680/admin');await admin.fill('#password',password);await admin.click('#login-submit');await admin.locator('#workspace').waitFor({state:'visible'});
  const now=new Date(),date=new Date(now.getTime()+7*3600000).toISOString().slice(0,10),end=new Date(now.getTime()+24*3600000+7*3600000).toISOString().slice(0,16);
  await admin.locator('#tools-settings').evaluate(e=>e.open=true);await admin.fill('#event-start-time',date+'T00:00');await admin.fill('#event-end-time',end);await admin.click('#save-event');await admin.locator('#event-message').filter({hasText:'Jadwal tersimpan'}).waitFor();
  await admin.fill('#member-code','ONLINE-001');await admin.waitForFunction(()=>document.getElementById('member-lookup-state').dataset.state==='ready');await admin.fill('#first-name','Nadia');await admin.fill('#merchant','Toy Store');await admin.fill('#receipt-number','CLOUD-001');await admin.fill('#amount','1500000');await admin.check('input[value="non_jewel"]');await admin.click('#save-purchase');await admin.locator('#save-message').filter({hasText:'tersimpan.'}).waitFor();
  const display=await context.newPage();await display.goto('http://127.0.0.1:18681/?display=screen');await display.locator('.first .score-value').filter({hasText:'30'}).waitFor();
  await admin.bringToFront();await admin.reload();await admin.locator('#workspace').waitFor({state:'visible'});await admin.locator('#history-card').evaluate(e=>e.open=true);await admin.getByRole('button',{name:'Hapus struk CLOUD-001',exact:true}).click();await admin.fill('#void-reason','Salah input online');await admin.click('#void-submit');await admin.locator('#void-dialog').waitFor({state:'hidden'});
  await display.bringToFront();await display.locator('#empty-state').waitFor({state:'visible',timeout:9000});
  if(errors.length)throw Error(errors.join('; '));console.log('PASS Cloud admin login/reload, live leaderboard across independent servers, Firestore persistence and cancellation.');
 }finally{if(browser)await browser.close();for(const s of servers)if(s.exitCode===null)await new Promise(r=>{s.once('exit',r);s.kill();});}
})().catch(e=>{console.error(e);process.exitCode=1;});
