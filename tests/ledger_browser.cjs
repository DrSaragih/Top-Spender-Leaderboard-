// Real admin workflow, with temporary data only.
const {chromium}=require('playwright'),{spawn}=require('child_process');
const fs=require('fs'),os=require('os'),path=require('path'),crypto=require('crypto');
(async()=>{
 const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'joy-ledger-')),port='18650',base='http://127.0.0.1:'+port;
 let server,browser;
 try{
  const password=crypto.randomBytes(20).toString('hex');
  server=spawn(path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python'),['server.py','--uji-coba','--test-database',path.join(temp,'test.sqlite3'),'--port',port],{cwd:root,env:{...process.env,ADMIN_PASSWORD:password,DATABASE_PATH:path.join(temp,'production.sqlite3'),COOKIE_SECURE:'0'},stdio:['ignore','pipe','pipe']});
  await new Promise((resolve,reject)=>{server.stdout.once('data',resolve);server.once('error',reject);server.once('exit',()=>reject(Error('Server exited')));});
  browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE||'/usr/bin/chromium'});
  const context=await browser.newContext(),errors=[];context.on('page',page=>page.on('pageerror',e=>errors.push(e.message)));
  const admin=await context.newPage();await admin.goto(base+'/admin');await admin.fill('#password',password);await admin.click('#login-submit');await admin.locator('#workspace').waitFor({state:'visible'});
  await admin.fill('#member-code','TF-900');await admin.waitForFunction(()=>document.getElementById('member-lookup-state').dataset.state==='ready');await admin.fill('#first-name','Nadia');
  await admin.fill('#merchant','Toy Store');await admin.fill('#receipt-number','BILL-01');await admin.check('input[name="jewelry-status"][value="non_jewel"]');await admin.fill('#amount','500000');
  for(let i=2;i<=3;i++){await admin.click('#add-receipt');const row=admin.locator('.receipt-row').nth(i-1);await row.locator('[data-field="merchant"]').fill('Store '+i);await row.locator('[data-field="receiptNumber"]').fill(i===3?' bill - 01 ':'BILL-02');await row.locator('input[value="non_jewel"]').check();await row.locator('[data-field="amount"]').fill('500000');}
  await admin.locator('.receipt-duplicate').first().filter({hasText:'Nomor struk sama'}).waitFor();
  await admin.click('#save-purchase');if((await (await admin.request.get(base+'/api/transactions')).json()).transactions.length)throw Error('Duplicate batch partially saved');
  await admin.locator('.receipt-row').nth(2).locator('[data-field="receiptNumber"]').fill('BILL-03');await admin.click('#save-purchase');await admin.locator('#save-message').filter({hasText:'tersimpan.'}).waitFor();await admin.locator('#member-total-points').filter({hasText:'30 poin'}).waitFor();
  await admin.click('#claim-typhoon');await admin.locator('#member-status-badge').filter({hasText:'Menunggu'}).waitFor();
  const publicPage=await context.newPage();await publicPage.goto(base+'/');await publicPage.locator('.first .score-value').filter({hasText:'30'}).waitFor();
  await admin.bringToFront();await admin.fill('#receipt-number',' B I L L - 0 1 ');await admin.locator('.receipt-duplicate').filter({hasText:'sudah tercatat'}).waitFor();
  if(!await admin.locator('#receipt-number').evaluate(e=>!!e.validationMessage))throw Error('Existing number has no field validation');
  await admin.locator('#history-card').evaluate(e=>e.open=true);await admin.fill('#history-search','BILL-01');await admin.waitForFunction(()=>document.querySelectorAll('#history-body tr').length===1);
  await admin.getByRole('button',{name:'Hapus struk BILL-01',exact:true}).click();await admin.locator('#void-dialog').waitFor({state:'visible'});await admin.click('#void-cancel');
  if((await (await admin.request.get(base+'/api/leaderboard')).json()).customers[0].points!==30)throw Error('Cancel dialog changed points');
  await admin.getByRole('button',{name:'Hapus struk BILL-01',exact:true}).click();await admin.fill('#void-reason','Nominal salah input');
  let dropped=false;await admin.route('**/api/transactions/void',async route=>{if(!dropped){await route.fetch();dropped=true;await route.abort('failed');}else await route.continue();});
  await admin.click('#void-submit');await admin.locator('#void-message').filter({hasText:'coba lagi'}).waitFor();await admin.click('#void-submit');await admin.locator('#void-dialog').waitFor({state:'hidden'});
  await admin.locator('#member-total-points').filter({hasText:'20 poin'}).waitFor();await admin.locator('#member-status-badge').filter({hasText:'Perlu pemeriksaan'}).waitFor();
  if(!await admin.locator('#member-game-action').isDisabled())throw Error('Invalid queued game can start');
  await publicPage.bringToFront();await publicPage.locator('.first .score-value').filter({hasText:'20'}).waitFor({timeout:7000});
  await admin.bringToFront();await admin.check('#history-voided');await admin.locator('#history-body tr.voided').waitFor();
  if(!(await admin.locator('#history-body').textContent()).includes('Nominal salah input'))throw Error('Void reason missing');
  await admin.fill('#history-search','');await admin.waitForFunction(()=>document.querySelectorAll('#history-body tr').length===3);
  const csv=await (await admin.request.get(base+'/api/export/transactions.csv')).text();if(!csv.includes('Dibatalkan')||!csv.includes('Nominal salah input'))throw Error('Export lost cancellation');
  for(const [width,height] of [[320,568],[390,844],[768,1024],[1280,720]]){await admin.setViewportSize({width,height});if(await admin.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Admin history overflow '+width);await admin.getByRole('button',{name:'Hapus struk BILL-02',exact:true}).click();if(await admin.locator('#void-dialog').evaluate(e=>e.getBoundingClientRect().right>innerWidth))throw Error('Dialog overflow');await admin.click('#void-cancel');}
  await admin.setViewportSize({width:1280,height:1000});await admin.screenshot({path:path.join(os.tmpdir(),'joy-admin-ledger.png'),fullPage:true});
  if(fs.existsSync(path.join(temp,'production.sqlite3')))throw Error('Production data touched');if(errors.length)throw Error(errors.join('; '));
  console.log('PASS duplicate number live validation, atomic 3 receipts, history search, cancel dialog, lost-response retry, live points, Typhoon hold, CSV audit, responsive admin.');
 }finally{if(browser)await browser.close();if(server&&server.exitCode===null)await new Promise(r=>{server.once('exit',r);server.kill();});fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exitCode=1;});
