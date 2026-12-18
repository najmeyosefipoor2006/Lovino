(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = $('planner').dataset.api;
  const number = value => new Intl.NumberFormat('fa-IR').format(value);
  const money = value => `${number(value)} تومان`;
  const labels = {todo:'انجام‌نشده',doing:'در حال انجام',done:'انجام‌شده',pending:'منتظر پاسخ',yes:'می‌آیند',no:'نمی‌آیند'};
  let state, editing, activeTab = 'profile', noticeTimer;
  const compared = new Set();
  const el = (tag, cls, text) => {const node = document.createElement(tag); if (cls) node.className = cls; if (text !== undefined) node.textContent = text; return node;};
  const button = (text, cls, action) => {const node = el('button',cls,text); node.type = 'button'; node.addEventListener('click',async event => {node.disabled = true; try {await action(event);} catch(error) {errorMessage(error.message);} finally {node.disabled = false;}}); return node;};
  function errorMessage(text) {$('plannerError').textContent = text; $('plannerError').hidden = false;}
  function notice(text) {$('plannerNotice').textContent = text; $('plannerNotice').hidden = false; clearTimeout(noticeTimer); noticeTimer = setTimeout(() => $('plannerNotice').hidden = true,7000);}
  async function api(path, method = 'GET', body) {
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(),30000);
    try {
      const response = await fetch(base + path,{method,credentials:'same-origin',signal:controller.signal,headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]').value},...(body !== undefined ? {body:JSON.stringify(body)} : {})});
      let data; try {data = await response.json();} catch {throw new Error('پاسخ سرور معتبر نیست؛ دوباره تلاش کن.');}
      if (!response.ok) throw new Error(data.error || 'این اطلاعات در دسترس نیست.');
      return data;
    } catch(error) {if (error.name === 'AbortError') throw new Error('زمان انتظار تمام شد؛ صفحه را تازه کن.'); throw error;} finally {clearTimeout(timer);}
  }
  async function refresh(profile = false) {state = await api('state/'); $('plannerError').hidden = true; renderSummary(); renderTasks(); renderGuests(); renderExpenses(); renderPackages(); if (profile) renderProfile();}
  function tab(name) {
    if (!['profile','packages','tasks','guests','expenses'].includes(name)) name = 'profile';
    activeTab = name;
    document.querySelectorAll('[data-tab]').forEach(node => {node.classList.toggle('active',node.dataset.tab === name); if (node.dataset.tab === name) node.setAttribute('aria-current','page'); else node.removeAttribute('aria-current');});
    document.querySelectorAll('.planner-section').forEach(node => node.hidden = node.id !== 'section-' + name);
    history.replaceState(null,'','#' + name);
  }
  function summaryCard(title,value,detail) {const node = el('div','summary-card'); node.append(el('span','',title),el('strong','',value),el('small','',detail)); return node;}
  function renderSummary() {
    const s = state.stats;
    $('summaryCards').replaceChildren(summaryCard('بودجه مراسم',state.profile.budget ? money(state.profile.budget) : 'هنوز ثبت نشده',state.profile.city || 'شهر مراسم را مشخص کن'),summaryCard('پیشرفت کارها',`${number(s.tasks_done)} از ${number(s.tasks_total)}`,s.tasks_overdue ? `${number(s.tasks_overdue)} کار با سررسید گذشته` : 'کارها را قدم‌به‌قدم جلو ببر'),summaryCard('مهمان‌های تأییدشده',`${number(s.guests_confirmed)} نفر`,`${number(s.guests_pending)} نفر منتظر پاسخ`),summaryCard('مانده پرداخت',money(s.unpaid),`مجموع هزینه ثبت‌شده: ${money(s.expense_total)}`));
    $('ceremonyCountdown').replaceChildren(el('span','',state.profile.wedding_date || 'تاریخ مراسم؟'));
    const days = state.days_until_ceremony;
    if (days !== null) $('ceremonyCountdown').append(el('strong','',number(Math.abs(days))),el('small','',days > 0 ? 'روز تا مراسم' : days === 0 ? 'روز مراسم رسیده' : 'روز از مراسم گذشته'));
  }
  function field(key,label,value = '',options = {}) {
    const wrap = el('label',`field${options.full ? ' full' : ''}`); wrap.append(el('span','',label));
    let input;
    if (options.choices) {input = el('select'); Object.entries(options.choices).forEach(([value,text]) => {const option = el('option','',text); option.value = value; input.append(option);});}
    else if (options.area) input = el('textarea');
    else {input = el('input'); input.type = options.type || 'text'; if (options.numeric) input.inputMode = 'numeric';}
    input.name = key; input.value = value ?? ''; input.required = Boolean(options.required); if (options.maxLength) input.maxLength = options.maxLength;
    if (options.hint) {input.placeholder = options.hint; wrap.append(input,el('small','',options.hint));} else wrap.append(input);
    return wrap;
  }
  function checks(title,name,options,chosen) {
    const box = el('fieldset','preference-group'), grid = el('div','check-grid'); box.append(el('legend','',title));
    Object.entries(options).forEach(([value,label]) => {const item = el('label'), check = el('input'); check.type = 'checkbox'; check.name = name; check.value = value; check.checked = chosen.includes(value); item.append(check,document.createTextNode(label)); grid.append(item);}); box.append(grid); return box;
  }
  function renderProfile() {
    const f = state.profile;
    $('profileFields').replaceChildren(field('budget','بودجه کل به تومان',f.budget,{numeric:true,hint:'مثلاً ۵۰۰۰۰۰۰۰۰؛ بدون واحد میلیون'}),field('guest_count','تعداد مهمان',f.guest_count,{numeric:true}),field('city','شهر مراسم',f.city,{maxLength:100}),field('style','سبک دلخواه',f.style,{maxLength:100,hint:'مثلاً مدرن، کلاسیک یا مینیمال'}),field('wedding_date','تاریخ مراسم',f.wedding_date,{hint:'شمسی: ۱۴۰۶/۰۲/۲۰ یا میلادی: 2027-05-10'}),field('notes','ترجیحات و یادداشت‌ها',(f.notes || []).join('\n'),{area:true,maxLength:10000,hint:'هر یادداشت در یک خط'}));
    const categories = Object.fromEntries(Object.entries(state.categories).filter(([key]) => !['reserve','misc'].includes(key)));
    const exclusions = {...categories}; delete exclusions.hall;
    $('profilePreferences').replaceChildren(checks('امکانات ضروری','facilities',{require_parking:'پارکینگ',require_open_space:'فضای باز'},['require_parking','require_open_space'].filter(key => f[key])),checks('دسته‌های مهم‌تر برای شما','priorities',categories,f.priorities || []),checks('دسته‌هایی که لازم نداری','excluded_categories',exclusions,f.excluded_categories || []));
    if (f.category_limits && Object.keys(f.category_limits).length) {const note = el('p','section-caption','سقف‌های اختصاصی هزینه که در چت گفته‌ای حفظ می‌شوند. برای تغییرشان به مشاور بگو.'); $('profilePreferences').append(note);}
  }
  function empty(container,text) {container.replaceChildren(el('div','empty-state',text));}
  function overdue(row) {return row.due_date && row.due_date < state.today;}
  function rowActions(kind,row) {const actions = el('div','record-actions'); actions.append(button('ویرایش','secondary-button',() => openRecord(kind,row)),button('حذف','text-button',async () => {if (!confirm(`«${row.title || row.name}» حذف شود؟`)) return; await api(`${kind}/${row.id}/`,'DELETE'); await refresh(); notice('رکورد حذف شد.');})); return actions;}
  function renderTasks() {
    if (!state) return;
    const filter = $('taskFilter').value;
    const rows = state.tasks.filter(row => filter === 'all' || (filter === 'overdue' ? overdue(row) && row.status !== 'done' : row.status === filter)).sort((a,b) => (a.status === 'done') - (b.status === 'done') || (a.due_date || '9999').localeCompare(b.due_date || '9999'));
    const list = $('taskList'); list.replaceChildren(); if (!rows.length) return empty(list,'کاری در این فهرست نیست. چک‌لیست پیشنهادی را اضافه کن یا کار تازه بنویس.');
    rows.forEach(row => {const card = el('article',`record-row ${row.status}${overdue(row) && row.status !== 'done' ? ' overdue' : ''}`), text = el('div'); text.append(el('h3','',row.title),el('span','badge',labels[row.status])); if (row.due_date_fa) text.append(el('span','badge',`${row.due_date_fa}${overdue(row) && row.status !== 'done' ? ' · سررسید گذشته' : ''}`)); text.append(el('p','',[row.assignee && `مسئول: ${row.assignee}`,row.note].filter(Boolean).join('\n'))); const actions = rowActions('tasks',row); actions.prepend(button(row.status === 'done' ? 'بازگشایی' : 'انجام شد ✓','secondary-button',async () => {await api(`tasks/${row.id}/`,'PATCH',{status:row.status === 'done' ? 'todo' : 'done'}); await refresh();})); card.append(text,actions); list.append(card);});
  }
  function renderGuests() {
    if (!state) return;
    const query = $('guestSearch').value.trim().toLocaleLowerCase(), filter = $('guestFilter').value;
    const rows = state.guests.filter(row => (filter === 'all' || row.rsvp === filter) && [row.name,row.group,row.phone,row.table_label].join(' ').toLocaleLowerCase().includes(query));
    const s = state.stats; $('guestSummary').textContent = `${number(s.guests_expected)} نفر حاضر یا منتظر پاسخ؛ تعداد مراسم: ${number(state.profile.guest_count || 0)} نفر.${state.profile.guest_count && s.guest_difference ? ` اختلاف: ${number(s.guest_difference)} نفر. تغییر فهرست به‌صورت خودکار بودجه را تغییر نمی‌دهد.` : ''}`;
    const list = $('guestList'); list.replaceChildren(); if (!rows.length) return empty(list,'مهمانی در این فهرست نیست. فرد یا خانواده را با تعداد نفرات اضافه کن.');
    rows.forEach(row => {const card = el('article','record-row'), text = el('div'); text.append(el('h3','',`${row.name} · ${number(row.party_size)} نفر`),el('span','badge',labels[row.rsvp])); text.append(el('p','',[row.group && `گروه: ${row.group}`,row.phone && `تماس: ${row.phone}`,row.table_label && `میز: ${row.table_label}`,row.dietary && `نیاز غذایی: ${row.dietary}`,row.note].filter(Boolean).join('\n'))); card.append(text,rowActions('guests',row)); list.append(card);});
  }
  function renderExpenses() {
    if (!state) return;
    const s = state.stats, summary = $('expenseSummary'); summary.replaceChildren();
    [['هزینه کل',s.expense_total],['پرداخت‌شده / بیعانه',s.paid],['باقی‌مانده پرداخت',s.unpaid],['مانده بودجه',s.budget_remaining],['مانده با سررسید گذشته',s.payments_overdue]].forEach(([label,value]) => {const card = el('div',value < 0 ? 'negative' : ''); card.append(el('span','',label),el('strong','',value === null ? 'بودجه مشخص نیست' : money(value))); summary.append(card);});
    const breakdown = new Map(); state.expenses.forEach(row => {const value = breakdown.get(row.category) || {amount:0,paid:0}; value.amount += row.amount; value.paid += row.paid; breakdown.set(row.category,value);});
    const table = el('table'), head = el('tr'); ['دسته','هزینه ثبت‌شده','پرداخت‌شده','مانده پرداخت'].forEach(text => head.append(el('th','',text))); table.append(head); breakdown.forEach((value,key) => {const row = el('tr'); [state.categories[key] || 'بدون دسته',money(value.amount),money(value.paid),money(value.amount - value.paid)].forEach(text => row.append(el('td','',text))); table.append(row);}); $('expenseBreakdown').replaceChildren(table);
    const list = $('expenseList'); list.replaceChildren(); if (!state.expenses.length) return empty(list,'هنوز هزینه‌ای ثبت نشده. قراردادها و پرداخت‌ها را اضافه کن یا برآورد پکیج را به این بخش بیاور.');
    state.expenses.forEach(row => {const card = el('article',`record-row${overdue(row) && row.paid < row.amount ? ' overdue' : ''}`), text = el('div'); text.append(el('h3','',`${row.title} · ${money(row.amount)}`),el('p','',`پرداخت‌شده: ${money(row.paid)} · مانده: ${money(row.amount - row.paid)}`)); if (row.due_date_fa) text.append(el('span','badge',`مهلت: ${row.due_date_fa}`)); text.append(el('p','',[row.vendor && `ارائه‌دهنده: ${row.vendor}`,row.note].filter(Boolean).join('\n'))); card.append(text,rowActions('expenses',row)); list.append(card);});
  }
  function comparePackages() {
    const selected = state.packages.filter(row => compared.has(row.id)), container = $('comparison'); container.hidden = selected.length < 2; container.replaceChildren(); if (selected.length < 2) return;
    const table = el('table'), head = el('tr'); head.append(el('th','','مقایسه نسخه‌های ذخیره‌شده')); selected.forEach(row => head.append(el('th','',`${row.title} · نسخه ${number(row.version)}`))); table.append(head);
    const rows = [['بودجه',pkg => money(pkg.budget)],['جمع خدمات',pkg => money(pkg.total_selected)],['بودجه آزاد',pkg => money(pkg.free_balance)],['تکمیل',pkg => pkg.complete ? 'تمام دسته‌ها' : `${number(pkg.selected_count)} دسته`],...Object.entries(state.categories).filter(([key]) => !['reserve','misc'].includes(key)).map(([key,label]) => [label,pkg => {const row = pkg.rows.find(row => row.key === key); return row?.service ? `${row.service.name} · ${money(row.service.cost)}` : row?.reason || '—';}])];
    rows.forEach(([label,value]) => {const row = el('tr'); row.append(el('th','',label)); selected.forEach(pkg => row.append(el('td','',value(pkg.snapshot)))); table.append(row);}); container.className = 'comparison'; container.append(table);
  }
  function renderPackages() {
    const list = $('packageList'); list.replaceChildren(); const existing = new Set(state.packages.map(row => row.id)); [...compared].forEach(id => {if (!existing.has(id)) compared.delete(id);}); comparePackages();
    if (!state.packages.length) return empty(list,'پکیجی ذخیره نشده. بودجه، شهر و تعداد مهمان را به مشاور بگو و پیشنهادش را اینجا ذخیره کن.');
    state.packages.forEach(row => {
      const pkg = row.snapshot, card = el('article',`package-saved${row.preferred ? ' preferred' : ''}`), heading = el('div','section-heading'), text = el('div');
      text.append(el('h3','',row.title),el('p','',`نسخه ${number(row.version)} · ${pkg.city} · ${number(pkg.guest_count)} مهمان · ${pkg.style}${pkg.scenario ? ' · سناریوی فرضی' : ''}`)); if (row.preferred) text.append(el('span','badge','انتخاب فعلی شما')); heading.append(text);
      const checkLabel = el('label','section-caption'), check = el('input'); check.type = 'checkbox'; check.checked = compared.has(row.id); check.addEventListener('change',() => {if (check.checked && compared.size >= 3) {check.checked = false; return notice('برای مقایسه تا سه نسخه انتخاب کن.');} check.checked ? compared.add(row.id) : compared.delete(row.id); comparePackages();}); checkLabel.append(check,document.createTextNode(' مقایسه')); heading.append(checkLabel); card.append(heading);
      card.append(el('p','',`جمع خدمات: ${money(pkg.total_selected)} · بودجه آزاد: ${money(pkg.free_balance)} · ${pkg.complete ? 'تمام دسته‌های درخواستی انتخاب شدند' : 'نیاز به تکمیل دارد'}`));
      const details = el('details'), summary = el('summary','','جزئیات خدمات، تماس و تقسیم بودجه'); details.append(summary);
      const grid = el('div','service-grid'); pkg.rows.forEach(item => {const service = el('div','service-card'); service.append(el('strong','',item.label),el('p','',`سهم: ${money(item.allocation)}`)); if (item.service) {const v = item.service; service.append(el('h3','',v.name),el('p','',`هزینه: ${money(v.cost)}\nآدرس: ${v.address || 'ثبت نشده'}\nتماس: ${v.phone || 'ثبت نشده'}`)); service.style.whiteSpace = 'pre-wrap'; if (v.is_demo) service.append(el('span','badge','نمایشی · تأییدنشده')); if (v.price_stale) service.append(el('span','badge','قیمت نیاز به استعلام')); service.append(button('جایگزینی این خدمت','secondary-button',async () => {await api(`packages/${row.id}/`,'POST',{action:'refresh',replace_category:item.key}); await refresh(); notice('نسخه تازه با جایگزین پیشنهادی ساخته شد؛ وضعیت دسته‌ها را بررسی کن.');}));} else service.append(el('p','',item.reason)); grid.append(service);});
      details.append(grid,el('p','',`سهم تکمیل‌نشده: ${money(pkg.pending_allocation)} · متفرقه: ${money(pkg.misc)} · ذخیره: ${money(pkg.reserve)}`)); [...pkg.advice,...pkg.notices].forEach(text => details.append(el('p','section-caption',text))); card.append(details);
      const actions = el('div','package-actions'), link = el('a','','دریافت متن پکیج'); link.href = base + `packages/${row.id}/export/`;
      actions.append(button(row.preferred ? 'لغو انتخاب' : 'انتخاب این پکیج','',async () => {await api(`packages/${row.id}/`,'PATCH',{preferred:!row.preferred}); await refresh(); notice('انتخاب ذخیره شد؛ خدمات هنوز رزرو نشده‌اند.');}),button('به‌روزرسانی قیمت‌ها','',async () => {await api(`packages/${row.id}/`,'POST',{action:'refresh'}); await refresh(); notice('نسخه تازه از قیمت‌های فعلی دیتابیس ساخته شد.');}),button('بازچینی با اطلاعات فعلی مراسم','',async () => {await api(`packages/${row.id}/`,'POST',{action:'refresh',use_current_profile:true}); await refresh(); notice('نسخه تازه با اطلاعات فعلی مراسم ساخته شد.');}),button('ثبت برآورد در هزینه‌ها','',async () => {if (!confirm('خدمات انتخاب‌شده به‌عنوان هزینه برآوردی با پرداخت صفر ثبت شوند؟ مبلغ قرارداد واقعی را بعداً جایگزین کن.')) return; const result = await api(`packages/${row.id}/`,'POST',{action:'expenses'}); await refresh(); tab('expenses'); notice(`${number(result.created)} هزینه برآوردی اضافه شد.`);}),link,button('تغییر عنوان','',async () => {const title = prompt('عنوان پکیج',row.title); if (title?.trim()) {await api(`packages/${row.id}/`,'PATCH',{title:title.trim()}); await refresh();}}),button('حذف','',async () => {if (confirm('این نسخه پکیج حذف شود؟ هزینه‌های ثبت‌شده باقی می‌مانند.')) {await api(`packages/${row.id}/`,'DELETE'); await refresh();}})); card.append(actions); list.append(card);
    });
  }
  function openRecord(kind,row = null) {
    if (!state) return;
    editing = {kind,row}; $('dialogError').hidden = true; const fields = $('recordFields'); fields.replaceChildren();
    const categories = {'':'بدون دسته',...state.categories};
    const r = row || {};
    const specs = kind === 'tasks' ? [['title','عنوان کار',r.title,{required:true,maxLength:200,full:true}],['category','دسته',r.category,{choices:categories}],['status','وضعیت',r.status || 'todo',{choices:{todo:labels.todo,doing:labels.doing,done:labels.done}}],['due_date','مهلت انجام',r.due_date_fa,{hint:'شمسی: ۱۴۰۶/۰۲/۲۰؛ خالی برای بدون مهلت'}],['assignee','مسئول',r.assignee,{maxLength:100}],['note','یادداشت',r.note,{area:true,full:true,maxLength:4000}]] : kind === 'guests' ? [['name','نام فرد یا خانواده',r.name,{required:true,maxLength:150}],['party_size','تعداد نفرات',r.party_size || 1,{numeric:true,required:true}],['group','گروه',r.group,{maxLength:100,hint:'مثلاً خانواده عروس یا دوستان'}],['rsvp','پاسخ دعوت',r.rsvp || 'pending',{choices:{pending:labels.pending,yes:labels.yes,no:labels.no}}],['phone','شماره تماس',r.phone,{maxLength:30}],['table_label','شماره یا نام میز',r.table_label,{maxLength:50}],['dietary','نیاز غذایی یا حساسیت',r.dietary,{maxLength:200,full:true}],['note','یادداشت',r.note,{area:true,maxLength:4000,full:true}]] : [['title','عنوان هزینه',r.title,{required:true,maxLength:200}],['category','دسته',r.category,{choices:categories}],['amount','مبلغ کل به تومان',r.amount ?? '',{numeric:true,required:true}],['paid','مجموع پرداخت‌شده / بیعانه',r.paid ?? 0,{numeric:true,required:true}],['due_date','مهلت پرداخت مانده',r.due_date_fa,{hint:'شمسی: ۱۴۰۶/۰۲/۲۰؛ خالی برای بدون مهلت'}],['vendor','ارائه‌دهنده',r.vendor,{maxLength:200}],['note','یادداشت و جزئیات قرارداد',r.note,{area:true,maxLength:4000,full:true}]];
    specs.forEach(args => fields.append(field(...args))); $('dialogTitle').textContent = `${row ? 'ویرایش' : 'افزودن'} ${kind === 'tasks' ? 'کار' : kind === 'guests' ? 'مهمان' : 'هزینه'}`; $('recordDialog').showModal(); fields.querySelector('input')?.focus();
  }
  function csv(rows,columns,filename) {
    const safe = value => {let text = String(value ?? ''); if (/^[\s]*[=+@-]/.test(text)) text = "'" + text; return '"' + text.replace(/"/g,'""') + '"';};
    const text = '\uFEFF' + [columns.map(([,label]) => safe(label)).join(','),...rows.map(row => columns.map(([key]) => safe(row[key])).join(','))].join('\r\n');
    const url = URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'})), link = el('a'); link.href = url; link.download = filename; document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url),1000);
  }
  document.querySelectorAll('[data-tab]').forEach(node => node.addEventListener('click',() => tab(node.dataset.tab)));
  document.querySelectorAll('[data-add]').forEach(node => node.addEventListener('click',() => openRecord(node.dataset.add)));
  $('closeDialog').addEventListener('click',() => $('recordDialog').close());
  $('recordForm').addEventListener('submit',async event => {
    event.preventDefault(); const form = event.currentTarget, data = Object.fromEntries(new FormData(form)); const current = editing; form.classList.add('record-form-busy');
    try {await api(`${current.kind}/${current.row ? current.row.id + '/' : ''}`,current.row ? 'PATCH' : 'POST',data); $('recordDialog').close(); await refresh(); notice('اطلاعات ذخیره شد.');} catch(error) {$('dialogError').textContent = error.message; $('dialogError').hidden = false;} finally {form.classList.remove('record-form-busy');}
  });
  $('profileForm').addEventListener('submit',async event => {
    event.preventDefault(); const form = event.currentTarget, fields = new FormData(form), data = Object.fromEntries(fields); delete data.csrfmiddlewaretoken; delete data.facilities;
    data.require_parking = fields.getAll('facilities').includes('require_parking'); data.require_open_space = fields.getAll('facilities').includes('require_open_space'); data.priorities = fields.getAll('priorities'); data.excluded_categories = fields.getAll('excluded_categories'); form.classList.add('record-form-busy');
    try {await api('profile/','PATCH',data); await refresh(true); notice('اطلاعات مراسم و حافظه چت به‌روز شد. برای پکیج تازه به مشاور بگو یا نسخه تازه بساز.');} catch(error) {errorMessage(error.message);} finally {form.classList.remove('record-form-busy');}
  });
  $('generateChecklist').addEventListener('click',async event => {const node = event.currentTarget; node.disabled = true; try {const result = await api('checklist/','POST',{}); await refresh(); notice(`${number(result.created)} کار پیشنهادی اضافه شد. تاریخ‌ها قابل ویرایش‌اند؛ کارهای قبلی تغییر نکردند.`);} catch(error) {errorMessage(error.message);} finally {node.disabled = false;}});
  $('syncGuests').addEventListener('click',async () => {try {const value = state.stats.guests_expected; if (!value) return notice('هنوز مهمان حاضر یا منتظر پاسخ نداری.'); if (!confirm(`تعداد مراسم به ${number(value)} نفر تغییر کند؟ پیشنهادهای ذخیره‌شده تغییر نمی‌کنند.`)) return; await api('profile/','PATCH',{guest_count:value}); await refresh(true); notice('تعداد مراسم به‌روز شد. پکیج را با تعداد تازه بازچینی کن.');} catch(error) {errorMessage(error.message);}});
  $('taskFilter').addEventListener('change',renderTasks); $('guestFilter').addEventListener('change',renderGuests); $('guestSearch').addEventListener('input',renderGuests);
  $('guestCsv').addEventListener('click',() => csv(state.guests,[['name','نام'],['party_size','تعداد نفرات'],['group','گروه'],['rsvp','پاسخ دعوت'],['phone','تماس'],['table_label','میز'],['dietary','نیاز غذایی'],['note','یادداشت']],'wedding-guests.csv'));
  $('expenseCsv').addEventListener('click',() => csv(state.expenses,[['title','عنوان'],['category','دسته'],['amount','مبلغ تومان'],['paid','پرداخت‌شده تومان'],['due_date_fa','مهلت شمسی'],['vendor','ارائه‌دهنده'],['note','یادداشت']],'wedding-expenses.csv'));
  window.addEventListener('hashchange',() => tab(location.hash.slice(1)));
  (async () => {try {await refresh(true); tab(location.hash.slice(1));} catch(error) {errorMessage(error.message);}})();
})();
