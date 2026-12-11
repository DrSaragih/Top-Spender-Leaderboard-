// Deterministic event clock belongs to this test process only, never the production server.
const {chromium}=require('playwright');
const {spawn}=require('child_process');
const fs=require('fs'),os=require('os'),path=require('path'),crypto=require('crypto');
(async()=>{
  const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'joy-typhoon-'));
  const base='http://127.0.0.1:'+(process.env.TEST_PORT||'18610');
  const venv=path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const python=process.env.PYTHON_BIN||(fs.existsSync(venv)?venv:'python3');let server,browser;
  try{
    const password=crypto.randomBytes(20).toString('hex');
    server=spawn(python,['server.py','--uji-coba','--test-database',path.join(temp,'test.sqlite3'),'--port',new URL(base).port],{cwd:root,env:{...process.env,PORT:new URL(base).port,HOST:'127.0.0.1',DATABASE_PATH:path.join(temp,'production.sqlite3'),ADMIN_PASSWORD:password,COOKIE_SECURE:'0'},stdio:['ignore','pipe','pipe']});
    await new Promise((resolve,reject)=>{server.stdout.once('data',resolve);server.once('error',reject);server.once('exit',()=>reject(Error('Test server failed to start')));});
    const executablePath=process.env.BROWSER_EXECUTABLE||(fs.existsSync('/usr/bin/chromium')?'/usr/bin/chromium':undefined);
    browser=await chromium.launch({executablePath,headless:true});
    const context=await browser.newContext({acceptDownloads:true});
    const errors=[];context.on('page',page=>page.on('pageerror',error=>errors.push(error.message)));
    const admin=await context.newPage(),board=await context.newPage(),top=await context.newPage();
    await board.goto(base+'/typhoon');await board.getByText('Sesi pertama · sebelum 22.00 WIB',{exact:true}).waitFor();
    await top.goto(base+'/');await top.locator('#empty-state').waitFor({state:'visible'});
    await admin.goto(base+'/admin');await admin.fill('#password',password);await admin.click('#login-submit');await admin.locator('#workspace').waitFor({state:'visible'});
    await admin.locator('#metric-receipts').filter({hasText:'0'}).waitFor();
    await admin.locator('#typhoon-rule-status').filter({hasText:'Aktif'}).waitFor({state:'attached'});if(await admin.locator('#typhoon-night-rule').inputValue()!=='true'||await admin.locator('#typhoon-late-rule').inputValue()!=='false')throw Error('Confirmed organizer defaults missing');await admin.locator('#tools-settings').evaluate(e=>e.open=true);await admin.locator('#typhoon-settings summary').click();
    await admin.fill('#typhoon-date','2026-12-12');await admin.selectOption('#typhoon-night-rule','true');await admin.selectOption('#typhoon-late-rule','false');
    await admin.click('#save-typhoon-rules');await admin.locator('#typhoon-rule-status').filter({hasText:'Aktif'}).waitFor({state:'attached'});
    await admin.locator('#tools-settings').evaluate(e=>e.open=false);
    if(await admin.locator('[role=tab], [role=tabpanel], [data-tab]').count())throw Error('Admin tabs remain');
    await admin.locator('#test-mode-banner').waitFor();
    if(await admin.locator('#category,[data-field=category] select').count())throw Error('Extra category menu remains');
    async function fillReceipt(index,category,number,amount){
      const row=admin.locator('.receipt-row').nth(index);
      await row.locator('[data-field=merchant]').fill('Toy Store');await row.locator('[data-field=receiptNumber]').fill(number);
      await row.locator('input[type=radio][value="'+category+'"]').check();await row.locator('[data-field=amount]').fill(String(amount));
    }
    async function prepareBatch(prefix){
      await fillReceipt(0,'non_jewel',prefix+'-001',300000);await admin.click('#add-receipt');
      await fillReceipt(1,'non_jewel',prefix+'-002',700000);await admin.click('#add-receipt');
      await fillReceipt(2,'jewel',prefix+'-003',500000);
    }
    await admin.fill('#member-code','TF-001');await admin.waitForFunction(()=>document.getElementById('member-lookup-state').dataset.state==='ready');await admin.fill('#first-name','Nadia');
    await prepareBatch('STR');await admin.setViewportSize({width:1280,height:900});await admin.screenshot({path:path.join(os.tmpdir(),'joy-admin-three-receipts.png'),fullPage:true});
    if(!await admin.locator('#add-receipt').isDisabled()||await admin.locator('.receipt-row').count()!==3)throw Error('Three-receipt input limit failed');
    const dropReceipt=async route=>{await route.fetch();await route.abort('failed');};
    await admin.route('**/api/transactions/batch',dropReceipt);await admin.click('#save-purchase');await admin.locator('#save-message.error').waitFor();await admin.unroute('**/api/transactions/batch',dropReceipt);
    if(!await admin.locator('#member-code').isDisabled())throw Error('Unconfirmed batch can switch customer');
    await admin.reload();await admin.locator('#workspace').waitFor({state:'visible'});await admin.waitForFunction(()=>{const e=document.getElementById('member-lookup-state');return e.dataset.state==='ready'&&e.dataset.code==='TF-001';});
    if(await admin.locator('.receipt-row').count()!==3)throw Error('Batch not restored after reload');
    await admin.click('#save-purchase');await admin.locator('#save-message').filter({hasText:'tersimpan.'}).waitFor();
    await admin.locator('#member-status-badge').filter({hasText:'Bisa ikut Typhoon'}).waitFor();
    await top.locator('.first .amount').filter({hasText:'21 poin'}).waitFor({timeout:7000});
    await admin.locator('#typhoon-eligibility').filter({hasText:'Memenuhi syarat'}).waitFor();
    if(await admin.locator('#typhoon-receipts input:checked').count()!==3)throw Error('Three receipts not selected');
    if(await admin.locator('#member-code').inputValue()!=='TF-001'||await admin.locator('#first-name').inputValue()!=='Nadia'||await admin.locator('#first-name').isEditable())throw Error('Known member identity not retained and protected');
    if((await admin.locator('#member-total-points').textContent())!=='21 poin')throw Error('Member points not shown next to input');
    if(await admin.locator('#typhoon-member-form,#typhoon-member-code').count())throw Error('Member must be entered twice');
    await admin.locator('#receipt-selection').evaluate(e=>e.open=true);await admin.locator('#typhoon-receipts input').first().uncheck();
    await admin.waitForTimeout(3500);
    if(await admin.locator('#typhoon-receipts input:checked').count()!==2||!await admin.locator('#claim-typhoon').isDisabled())throw Error('Polling reset manual receipt selection');
    await admin.locator('#typhoon-receipts input').first().check();await admin.locator('#receipt-selection').evaluate(e=>e.open=false);

    // Deliver the request but drop its response, then recover with the original idempotency key.
    const dropResponse=async route=>{await route.fetch();await route.abort('failed');};
    await admin.route('**/api/typhoon/claim',dropResponse);await admin.click('#claim-typhoon');
    await admin.locator('#typhoon-claim-message.error').waitFor();await admin.unroute('**/api/typhoon/claim',dropResponse);
    await admin.click('#claim-typhoon');await admin.locator('#typhoon-claim-message').filter({hasText:'Tiket terbit'}).waitFor();
    await board.locator('#public-queue .queue-identity b').filter({hasText:'Nadia'}).waitFor({timeout:7000});
    await admin.locator('#typhoon-rule-status').filter({hasText:'dikunci'}).waitFor({state:'attached'});
    await admin.locator('#tools-settings').evaluate(e=>e.open=true);await admin.locator('#typhoon-settings').evaluate(e=>e.open=true);
    if(!await admin.locator('#typhoon-date').isEnabled()||!await admin.locator('#typhoon-start-time').isEnabled()||!await admin.locator('#typhoon-night-time').isEnabled()||!await admin.locator('#typhoon-end-time').isEnabled()||!await admin.locator('#save-typhoon-rules').isEnabled())throw Error('Schedule controls locked after ticket');
    if(!await admin.locator('#typhoon-night-rule').isDisabled()||!await admin.locator('#typhoon-late-rule').isDisabled())throw Error('Entitlement rules unlocked after ticket');
    await admin.fill('#typhoon-end-time','2026-12-13T00:30');await admin.click('#save-typhoon-rules');await admin.locator('#typhoon-rules-message').filter({hasText:'Jadwal tersimpan'}).waitFor();
    await admin.locator('#tools-settings').evaluate(e=>e.open=false);

    const stats=await (await admin.request.get(base+'/api/overview')).json();
    if(stats.receiptCount!==3||stats.typhoon.counts.queued!==1||stats.totalPoints!==21)throw Error('Linked ledger or retry counts incorrect');
    await admin.locator('#member-game-action').filter({hasText:'Mulai bermain'}).click();
    await board.locator('#current-player .eyebrow').filter({hasText:'SEDANG BERMAIN'}).waitFor({timeout:7000});
    await admin.locator('#member-status-badge').filter({hasText:'Sedang bermain'}).waitFor({timeout:7000});
    const queuedSnapshot=await (await admin.request.get(base+'/api/typhoon')).json();
    if(JSON.stringify(queuedSnapshot).includes('STR-001')||Object.hasOwn(queuedSnapshot.tickets[0],'id'))throw Error('Private receipt/ticket leaked');
    for(const [i,name] of ['Alexandria'.repeat(4),'Clara','Dewi','Eka'].entries()){
      const purchase={id:crypto.randomUUID(),firstName:name,memberCode:'TY-'+i,amount:1500000,category:'fashion',merchant:'Toy Store',receiptNumber:'QUEUE-'+i,purchasedAt:'2026-12-12T19:00:00+07:00'};
      if((await admin.request.post(base+'/api/transactions',{headers:{'X-Toy-Admin':'1'},data:purchase})).status()!==201)throw Error('Queue fixture receipt failed');
      if((await admin.request.post(base+'/api/typhoon/claim',{headers:{'X-Toy-Admin':'1'},data:{id:crypto.randomUUID(),memberCode:purchase.memberCode,receiptIds:[purchase.id]}})).status()!==200)throw Error('Queue fixture ticket failed');
    }
    await board.locator('#count-queued').filter({hasText:'4'}).waitFor({timeout:7000});
    // A delayed lookup for the old customer must never overwrite the next customer.
    let lookupStarted,oldDelivered;const started=new Promise(r=>lookupStarted=r),delivered=new Promise(r=>oldDelivered=r);
    const slowLookup=async route=>{const response=await route.fetch();lookupStarted();await new Promise(r=>setTimeout(r,1200));await route.fulfill({response});oldDelivered();};
    await admin.route('**/api/typhoon/member?code=TF-001',slowLookup);await admin.fill('#member-code','TF-001');await started;
    await admin.fill('#member-code','TY-1');await admin.waitForFunction(()=>{const e=document.getElementById('member-lookup-state');return e.dataset.state==='ready'&&e.dataset.code==='TY-1';});await delivered;
    if(await admin.locator('#member-heading').textContent()!=='Clara'||await admin.locator('#first-name').inputValue()!=='Clara')throw Error('Stale lookup overwrote the current member');
    await admin.unroute('**/api/typhoon/member?code=TF-001',slowLookup);await admin.fill('#member-code','TF-001');await admin.locator('#member-status-badge').filter({hasText:'Sedang bermain'}).waitFor({timeout:7000});

    if(await board.locator('.queue-item').count()!==3)throw Error('Public next-three queue incorrect');
    for(const [width,height] of [[320,568],[390,844],[768,1024],[1280,720],[1920,1080],[3840,2160]]){
      await board.setViewportSize({width,height});await admin.setViewportSize({width,height});
      if(await board.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Typhoon horizontal overflow '+width+' '+JSON.stringify(await board.evaluate(()=>({scroll:document.documentElement.scrollWidth,items:[...document.querySelectorAll('main *')].map(e=>({class:e.className,right:e.getBoundingClientRect().right,left:e.getBoundingClientRect().left})).filter(e=>e.right>innerWidth+1||e.left< -1)}))));
      for(const details of ['','tools-settings','data-tools','history-card']){
        if(details)await admin.locator('#'+details).evaluate(e=>e.open=true);
        if(await admin.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Admin overflow '+details+' '+width);
        if(details)await admin.locator('#'+details).evaluate(e=>e.open=false);
      }
      if(width===1280||width===1920){if(await board.evaluate(()=>document.documentElement.scrollHeight>innerHeight+1))throw Error('Typhoon signage needs scrolling '+width);}
      console.log('PASS Typhoon and integrated admin viewport',width,height);
    }
    await board.setViewportSize({width:1920,height:1080});await board.evaluate(()=>document.fonts.ready);await board.screenshot({path:path.join(os.tmpdir(),'joy-typhoon-desktop.png'),fullPage:true});
    await board.setViewportSize({width:390,height:844});await board.screenshot({path:path.join(os.tmpdir(),'joy-typhoon-phone.png'),fullPage:true});
    await admin.setViewportSize({width:1280,height:900});await admin.screenshot({path:path.join(os.tmpdir(),'joy-integrated-admin.png'),fullPage:true});
    await board.keyboard.press('m');if(!await board.locator('body.paused').count())throw Error('Typhoon pause shortcut');
    await board.emulateMedia({reducedMotion:'reduce'});if(await board.locator('.mascot').evaluate(item=>getComputedStyle(item).animationName)!=='none')throw Error('Reduced motion ignored');
    await context.setOffline(true);await board.locator('#connection-status').filter({hasText:'data terakhir'}).waitFor({timeout:15000});
    if(!await board.locator('#current-player h2').filter({hasText:'Nadia'}).isVisible())throw Error('Offline data lost');
    await context.setOffline(false);await board.waitForFunction(()=>document.getElementById('connection-status').textContent==='',{},{timeout:15000});
    await admin.locator('#typhoon-queue button').filter({hasText:'Selesaikan'}).click();
    await board.locator('#count-completed').filter({hasText:'1'}).waitFor({timeout:7000});
    await board.locator('#current-player h2.long-name').waitFor({timeout:7000});
    for(const [width,height] of [[1280,720],[1920,1080]]){await board.setViewportSize({width,height});if(await board.evaluate(()=>document.documentElement.scrollHeight>innerHeight+1))throw Error('Long-name signage needs scrolling '+width);}
    await admin.locator('#data-tools').evaluate(e=>e.open=true);const waiting=admin.waitForEvent('download');await admin.click('[data-export="typhoon"]');const download=await waiting;const exported=path.join(temp,'typhoon.csv');await download.saveAs(exported);
    const csv=fs.readFileSync(exported,'utf8');if(!csv.includes('STR-001')||!csv.includes('STR-003')||!csv.includes('completed'))throw Error('Typhoon export incomplete');
    await admin.locator('#data-tools').evaluate(e=>e.open=false);await admin.fill('#member-code','tf-001');await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();if(!await admin.locator('#claim-typhoon').isDisabled())throw Error('Used member can claim again');
    await admin.click('#test-session-night');await board.locator('#session-label').filter({hasText:'Sesi malam'}).waitFor({timeout:7000});
    await admin.locator('#member-status-badge').filter({hasText:'Belum memenuhi'}).waitFor({timeout:7000});
    await prepareBatch('NIGHT');await admin.click('#save-purchase');await admin.locator('#member-total-points').filter({hasText:'42 poin'}).waitFor();
    await admin.locator('#member-status-badge').filter({hasText:'Bisa ikut Typhoon'}).waitFor();await admin.click('#claim-typhoon');
    await admin.locator('#member-game-action').filter({hasText:'Mulai bermain'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sedang bermain'}).waitFor();
    await admin.locator('#member-game-action').filter({hasText:'Selesaikan permainan'}).click();await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();
    await fillReceipt(0,'non_jewel','EXTRA-001',1500000);await admin.click('#save-purchase');await admin.locator('#member-total-points').filter({hasText:'72 poin'}).waitFor();
    if(await admin.locator('#member-status-badge').textContent()!=='Sudah bermain')throw Error('Additional spend re-enabled an exhausted game quota');
    const finalMember=await (await admin.request.get(base+'/api/typhoon/member?code=TF-001')).json();
    if(finalMember.tickets.length!==2||finalMember.availableSlot!==null||!finalMember.tickets.every(ticket=>ticket.status==='completed'))throw Error('Day/night quota failed');

    // A precise test clock and editable dates must preserve already consumed game quotas.
    await admin.fill('#test-clock-input','2026-12-12T23:15');await admin.click('#set-test-clock');await admin.locator('#test-clock-now').filter({hasText:'23.15'}).waitFor();
    await admin.locator('#tools-settings').evaluate(e=>e.open=true);await admin.locator('#typhoon-settings').evaluate(e=>e.open=true);
    await admin.fill('#typhoon-date','2026-12-13');await admin.locator('#typhoon-start-time').focus();
    await admin.click('#save-typhoon-rules');await admin.waitForFunction(()=>document.getElementById('rules-event-date').textContent.includes('13/12'));
    await admin.fill('#test-clock-input','2026-12-13T20:15');await admin.click('#set-test-clock');
    await admin.locator('#member-status-badge').filter({hasText:'Sudah bermain'}).waitFor();
    const moved=await (await admin.request.get(base+'/api/typhoon/member?code=TF-001')).json();
    if(moved.tickets.length!==2||moved.availableSlot!==null)throw Error('Date change reopened member quota or hid history');
    await admin.locator('#tools-settings').evaluate(e=>e.open=false);
    await admin.setViewportSize({width:1280,height:900});await admin.screenshot({path:path.join(os.tmpdir(),'joy-time-controls.png'),fullPage:true});
    if(fs.existsSync(path.join(temp,'production.sqlite3')))throw Error('Test mode wrote to the production database');
    if(errors.length)throw Error('Browser JavaScript errors: '+errors.join('; '));
    console.log('PASS: one batch of three receipts for both programs, minimum Rp300000, two category buttons, Luxury points, confirmed rule defaults, receipt recovery after reload, ticket retry after dropped response, server quota, live queue lifecycle, editable schedule after tickets, custom test clock, preserved quotas across dates, locked entitlement rules, private receipt data, single-page admin, automatic member lookup, retained identity, six viewports, signage, motion/reduced motion, offline recovery and complete Typhoon CSV.');
  }finally{if(browser)await browser.close();if(server){server.kill();await new Promise(resolve=>{if(server.exitCode!==null)resolve();else server.once('exit',resolve);});}fs.rmSync(temp,{recursive:true,force:true});}
})().catch(error=>{console.error(error);process.exitCode=1;});
