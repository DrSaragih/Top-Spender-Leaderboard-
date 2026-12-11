const {chromium}=require('playwright');
const {spawn}=require('child_process');
const fs=require('fs'),os=require('os'),path=require('path'),crypto=require('crypto');
(async()=>{
 const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'joy-main-'));
 const port=process.env.TEST_PORT||'18610',base='http://127.0.0.1:'+port;
 const python=process.env.PYTHON_BIN||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 let server,browser;
 try{
  const password=crypto.randomBytes(20).toString('hex');
  server=spawn(python,['server.py','--uji-coba','--test-database',path.join(temp,'test.sqlite3'),'--port',port],{cwd:root,env:{...process.env,ADMIN_PASSWORD:password,DATABASE_PATH:path.join(temp,'production.sqlite3'),COOKIE_SECURE:'0'},stdio:['ignore','pipe','pipe']});
  await new Promise((resolve,reject)=>{server.stdout.once('data',resolve);server.once('error',reject);server.once('exit',()=>reject(Error('Test server failed')));});
  browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE||'/usr/bin/chromium'});
  const context=await browser.newContext({acceptDownloads:true}),errors=[];context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
  const admin=await context.newPage();await admin.goto(base+'/admin');await admin.fill('#password',password);await admin.click('#login-submit');await admin.locator('#workspace').waitFor({state:'visible'});
  if(await admin.locator('[role=tab],#timer-form,#typhoon-rules-form,a[href="/typhoon"]').count())throw Error('Separate schedule or public Typhoon dashboard remains');
  await admin.locator('#tools-settings').evaluate(e=>e.open=true);await admin.fill('#event-end-time','2026-12-13T00:30');await admin.click('#save-event');await admin.locator('#event-message').filter({hasText:'Jadwal tersimpan'}).waitFor();
  const event=await (await admin.request.get(base+'/api/event')).json(),collection=await (await admin.request.get(base+'/api/collection')).json();
  if(Date.parse(event.schedule.endsAt)!==Date.parse(collection.deadline)||new Date(Date.parse(event.schedule.nightStartsAt)+7*3600000).getUTCHours()!==22)throw Error('Schedule not shared or Typhoon boundary moved');
  await admin.locator('#tools-settings').evaluate(e=>e.open=false);
  async function selectMember(code,name){await admin.fill('#member-code',code);await admin.waitForFunction(code=>{const e=document.getElementById('member-lookup-state');return e.dataset.state==='ready'&&e.dataset.code===code;},code);if(await admin.locator('#first-name').isEditable())await admin.fill('#first-name',name);}
  async function fillRow(index,number,amount,category){const row=admin.locator('.receipt-row').nth(index);await row.locator('[data-field=merchant]').fill('Toy Store');await row.locator('[data-field=receiptNumber]').fill(number);await row.locator('[data-field=amount]').fill(String(amount));await row.locator('input[type=radio][value="'+category+'"]').check();}
  async function batch(prefix){await fillRow(0,prefix+'-1',300000,'non_jewel');await admin.click('#add-receipt');await fillRow(1,prefix+'-2',700000,'non_jewel');await admin.click('#add-receipt');await fillRow(2,prefix+'-3',500000,'jewel');}
  await selectMember('TF-001','Nadia');await batch('DAY');
  if(!await admin.locator('#add-receipt').isDisabled()||await admin.locator('#category').count())throw Error('Receipt limit or category UI');
  const drop=async route=>{await route.fetch();await route.abort('failed');};await admin.route('**/api/transactions/batch',drop);await admin.click('#save-purchase');await admin.locator('#save-message.error').waitFor();await admin.unroute('**/api/transactions/batch',drop);
  if(!await admin.locator('#member-code').isDisabled())throw Error('Ambiguous save allows member switch');
  await admin.reload();await admin.locator('#workspace').waitFor({state:'visible'});await admin.waitForFunction(()=>document.getElementById('member-lookup-state').dataset.state==='ready');
  if(await admin.locator('.receipt-row').count()!==3)throw Error('Pending batch lost after reload');
  await admin.click('#save-purchase');await admin.locator('#member-total-points').filter({hasText:'21 poin'}).waitFor();await admin.locator('#member-status-badge').filter({hasText:'Bisa ikut Typhoon'}).waitFor();
  if(await admin.locator('#member-code').inputValue()!=='TF-001'||await admin.locator('#first-name').isEditable())throw Error('Member identity not retained');
  await admin.locator('#receipt-selection').evaluate(e=>e.open=true);await admin.locator('#typhoon-receipts input').first().uncheck();await admin.waitForTimeout(3300);if(await admin.locator('#typhoon-receipts input:checked').count()!==2||!await admin.locator('#claim-typhoon').isDisabled())throw Error('Polling replaced receipt choice');await admin.locator('#typhoon-receipts input').first().check();await admin.locator('#receipt-selection').evaluate(e=>e.open=false);
  await admin.route('**/api/typhoon/claim',drop);await admin.click('#claim-typhoon');await admin.locator('#typhoon-claim-message.error').waitFor();await admin.unroute('**/api/typhoon/claim',drop);await admin.click('#claim-typhoon');await admin.locator('#member-status-badge').filter({hasText:'Menunggu'}).waitFor();
  await admin.locator('#member-game-action').filter({hasText:'Mulai bermain'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sedang bermain'}).waitFor();await admin.locator('#member-game-action').filter({hasText:'Selesaikan permainan'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();
  await admin.fill('#test-clock-input','2026-12-12T22:15');await admin.click('#set-test-clock');await admin.locator('#member-status-badge').filter({hasText:'Belum memenuhi'}).waitFor();
  await batch('NIGHT');await admin.click('#save-purchase');await admin.locator('#member-total-points').filter({hasText:'42 poin'}).waitFor();await admin.locator('#member-status-badge').filter({hasText:'Bisa ikut Typhoon'}).waitFor();await admin.click('#claim-typhoon');
  await admin.locator('#member-game-action').filter({hasText:'Mulai bermain'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sedang bermain'}).waitFor();await admin.locator('#member-game-action').filter({hasText:'Selesaikan permainan'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();
  await fillRow(0,'EXTRA',1500000,'non_jewel');await admin.click('#save-purchase');await admin.locator('#member-total-points').filter({hasText:'72 poin'}).waitFor();if(await admin.locator('#member-status-badge').textContent()!=='Sudah bermain')throw Error('Spend reset game quota');
  const state=await (await admin.request.get(base+'/api/typhoon/member?code=TF-001')).json();if(state.tickets.length!==2||state.availableSlot!==null)throw Error('Two-session quota failed');
  await admin.locator('#tools-settings').evaluate(e=>e.open=true);if(!await admin.locator('#save-event').isEnabled())throw Error('Schedule locked');await admin.fill('#event-start-time','2026-12-13T00:00');await admin.fill('#event-end-time','2026-12-14T00:30');const saving=admin.waitForResponse(r=>r.url().endsWith('/api/event')&&r.request().method()==='POST');await admin.click('#save-event');await saving;await admin.fill('#test-clock-input','2026-12-13T20:15');await admin.click('#set-test-clock');await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();await admin.locator('#tools-settings').evaluate(e=>e.open=false);
  for(const [width,height] of [[320,568],[390,844],[768,1024],[1280,720],[1920,1080],[3840,2160]]){await admin.setViewportSize({width,height});for(const id of ['', 'tools-settings','data-tools','history-card']){if(id)await admin.locator('#'+id).evaluate(e=>e.open=true);if(await admin.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Admin overflow '+width+' '+id);if(id)await admin.locator('#'+id).evaluate(e=>e.open=false);}console.log('PASS main admin viewport',width,height);}
  await admin.setViewportSize({width:1280,height:900});await admin.screenshot({path:path.join(os.tmpdir(),'joy-unified-admin.png'),fullPage:true});
  await admin.locator('#data-tools').evaluate(e=>e.open=true);const downloading=admin.waitForEvent('download');await admin.click('[data-export=typhoon]');const download=await downloading;const file=path.join(temp,'tickets.csv');await download.saveAs(file);const csv=fs.readFileSync(file,'utf8');if(!csv.includes('DAY-1')||!csv.includes('NIGHT-3')||!csv.includes('completed'))throw Error('CSV lost ticket receipts');
  if(fs.existsSync(path.join(temp,'production.sqlite3')))throw Error('Trial touched production');if(errors.length)throw Error(errors.join('; '));
  console.log('PASS one schedule, fixed 22:00 opportunity, batch retry, retained member, game lifecycle, date edits preserve quota, CSV and responsive admin without a separate Typhoon screen.');
 }finally{if(browser)await browser.close();if(server&&server.exitCode===null)await new Promise(r=>{server.once('exit',r);server.kill();});fs.rmSync(temp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
