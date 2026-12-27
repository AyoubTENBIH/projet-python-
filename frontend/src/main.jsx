import Admin from './Admin';
import React, { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Routes, Route, NavLink, useNavigate, useParams, Navigate } from 'react-router-dom';
import { LayoutDashboard, Users, CreditCard, ChartNoAxesCombined, Layers, MessageCircle, Sparkles, FileBarChart, Settings, HelpCircle, Bell, Plus, Download, ArrowUpRight, Menu, X, Send, Search, Activity, CalendarDays, LogOut } from 'lucide-react';
import { ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, PieChart, Pie, Cell } from 'recharts';
import { plans, planDetails as defaultPlanDetails, active, metrics, exportCSV } from './data';
import { api } from './api';
import './style.css';

const nav = [['Administration', Settings], ['Overview', LayoutDashboard], ['Subscribers', Users], ['Subscriptions', CreditCard], ['Analytics', ChartNoAxesCombined], ['Cohorts', Layers], ['WhatsApp', MessageCircle], ['AI Assistant', Sparkles], ['Reports', FileBarChart]];
const slug = s => s.toLowerCase().replaceAll(' ', '-');
const fmt = d => d ? new Date(d + 'T12:00:00').toLocaleDateString('en-GB') : '—';
const colors = ['#7D39EB', '#C6FF33', '#BDA0F8'];
const badge = s => <span className={'badge ' + s.toLowerCase()}>{s}</span>;
const initials = n => n.split(' ').map(x => x[0]).join('').slice(0, 2).toUpperCase();

function toPlanDetails(list) {
  return Object.fromEntries(list.map(item => [item.name, { price: Number(item.price), description: item.description }]));
}

function App() {
  const [rows, setRows] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [planDetails, setPlanDetails] = useState(defaultPlanDetails);
  const [modal, setModal] = useState(null), [period, setPeriod] = useState('6'), [mobile, setMobile] = useState(false), [connected, setConnected] = useState(true), [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true), [error, setError] = useState('');
  const noticeTimer = useRef(null);
  const go = useNavigate();

  const refresh = async () => {
    const [subscribers, planList, reminderList] = await Promise.all([api.subscribers(), api.plans(), api.reminders()]);
    setRows(subscribers);
    setPlanDetails(toPlanDetails(planList));
    setReminders(reminderList);
    setError('');
  };

  useEffect(() => {
    refresh().catch(err => setError(err.message || 'Impossible de joindre le backend')).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const selector = '.scroll-list, .tablewrap, .chat-log, .conversation-list, .messages';
    const onWheel = e => {
      if (e.ctrlKey || !e.deltaY) return;
      const box = e.target.closest(selector);
      if (!box) return;
      const noScroll = box.scrollHeight <= box.clientHeight + 1;
      const atTop = box.scrollTop <= 0 && e.deltaY < 0;
      const atBottom = box.scrollTop + box.clientHeight >= box.scrollHeight - 1 && e.deltaY > 0;
      if (!(noScroll || atTop || atBottom)) return;
      let parent = box.parentElement;
      while (parent && parent !== document.body) {
        const overflowY = getComputedStyle(parent).overflowY;
        if ((overflowY === 'auto' || overflowY === 'scroll' || overflowY === 'overlay') && parent.scrollHeight > parent.clientHeight + 1) {
          parent.scrollTop += e.deltaY;
          e.preventDefault();
          return;
        }
        parent = parent.parentElement;
      }
    };
    document.addEventListener('wheel', onWheel, { passive: false });
    return () => document.removeEventListener('wheel', onWheel);
  }, []);

  const notify = s => {
    setNotice(s);
    clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(''), 3000);
  };
  const m = metrics(rows);
  const props = { rows, reminders, modal: setModal, period, setPeriod, connected, setConnected, notify, m, planDetails, refresh };
  return <div className="shell">
    <aside className={mobile ? 'open' : ''}>
      <div className="brand"><span className="logo">S</span><div><b>Sublytic</b><small>Subscription Intelligence</small></div><button className="mobile" onClick={() => setMobile(false)}><X /></button></div>
      <nav className="nav">
        <div className="navlabel">WORKSPACE</div>
        {nav.map(([name, I]) => <NavLink key={name} end to={'/' + slug(name)} onClick={() => setMobile(false)}><I size={19} />{name}</NavLink>)}
      </nav>
      <div className="bottom">
        <NavLink to="/settings"><Settings size={19} />Settings</NavLink>
        <button onClick={() => { setModal({ type: 'help' }); setMobile(false) }}><HelpCircle size={19} /> Help & Support</button>
        <div className="profile"><span className="avatar">AD</span><div><b>Admin</b><small>Workspace admin</small></div></div>
      </div>
    </aside>
    <main>
      <header>
        <button className="mobile" onClick={() => setMobile(true)}><Menu /></button>
        <span className="crumb">Formation en ligne / <b>Sublytic</b></span>
        <div className="actions">
          <select value={period} onChange={e => setPeriod(e.target.value)}><option value="3">Last 3 months</option><option value="6">Last 6 months</option><option value="12">Last 12 months</option></select>
          <button onClick={() => go('/whatsapp')}><span className={'dot ' + (!connected ? 'off' : '')} /> WhatsApp</button>
          <button className="bell" onClick={() => setModal({ type: 'notifications' })} aria-label="Notifications"><Bell size={18} />{reminders.length > 0 && <span className="bell-count">{reminders.length}</span>}</button>
          <span className="avatar">AD</span>
        </div>
      </header>
      {loading && <section><div className="card">Chargement des données depuis PostgreSQL…</div></section>}
      {error && <section><div className="card">Backend indisponible : {error}. Vérifiez que FastAPI tourne sur le port 8000. <button className="primary" onClick={() => { setLoading(true); refresh().catch(err => setError(err.message)).finally(() => setLoading(false)); }}>Réessayer</button></div></section>}
      {!loading && !error && <Routes>
        <Route path="/administration" element={<Admin {...props} />} />
        <Route path="/" element={<Navigate to="/overview" />} />
        {['overview', 'analytics'].map(p => <Route key={p} path={'/' + p} element={<Dashboard {...props} analytics={p === 'analytics'} />} />)}
        <Route path="/subscribers" element={<People {...props} />} />
        <Route path="/subscribers/:id" element={<Detail {...props} />} />
        <Route path="/subscriptions" element={<People {...props} subs />} />
        <Route path="/cohorts" element={<Cohorts {...props} />} />
        <Route path="/whatsapp" element={<WhatsApp {...props} />} />
        <Route path="/ai-assistant" element={<AI {...props} />} />
        <Route path="/reports" element={<Reports {...props} />} />
        <Route path="/settings" element={<section><h1>Settings</h1><div className="card">Workspace: Sublytic · Formation en ligne · Admin<br />Mode: API FastAPI · PostgreSQL</div></section>} />
        <Route path="*" element={<Navigate to="/overview" />} />
      </Routes>}
    </main>
    {modal && <Modal {...props} value={modal} close={() => setModal(null)} />}
    {notice && <div className="toast">{notice}</div>}
  </div>
}

function Head({ title, sub, children }) { return <div className="head"><div><h1>{title}</h1><p>{sub}</p></div><div className="actions">{children}</div></div> }
function Stats({ items }) { return <div className="stats">{items.map(([label, val], i) => <div className="card stat" key={label}><span className="staticon">{[Users, Activity, Layers, ChartNoAxesCombined].map((I, j) => j === i % 4 ? <I key={j} size={19} /> : null)}</span><p>{label}</p><strong>{val}</strong></div>)}</div> }

function Dashboard({ rows, m, period, analytics }) {
  const go = useNavigate();
  const [overview, setOverview] = useState(null);
  useEffect(() => { api.overview(period).then(setOverview).catch(() => setOverview(null)); }, [period, rows]);
  const data = overview?.series || [];
  const dist = overview?.distribution || plans.map(p => ({ name: p, value: rows.filter(r => r.plan === p).length }));
  const stats = overview?.metrics;
  const view = stats ? { total: stats.total, act: stats.active, churn: stats.churned, retention: stats.retention, rate: stats.churn_rate } : m;
  const expirations = overview?.expirations || rows.filter(r => r.status === 'Expiring');
  return <section className="page-dash">
    <Head title={analytics ? 'Analytics' : 'Overview'} sub={analytics ? 'Explore subscription performance and retention.' : 'Plateforme de formation en ligne · 3 formules mensuelles en DH.'} />
    <Stats items={[['Total Subscribers', view.total], ['Active Subscribers', view.act], ['Retention Rate', view.retention + '%'], ['Churn Rate', view.rate + '%']]} />
    <div className="charts">
      <div className="card"><h2>Retention Overview</h2><p>Rétention et résiliation des abonnements de formation</p><ResponsiveContainer width="100%" height={180}><LineChart data={data}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" /><YAxis domain={[0, 100]} /><Tooltip /><Line dataKey="retention" stroke="#7D39EB" strokeWidth={3} /><Line dataKey="churn" stroke="#e05b70" strokeWidth={2} /></LineChart></ResponsiveContainer></div>
      <div className="card"><h2>Répartition des formules de formation</h2><ResponsiveContainer width="100%" height={148}><PieChart><Pie data={dist} dataKey="value" innerRadius={42} outerRadius={62} paddingAngle={3}>{dist.map((d, i) => <Cell key={i} fill={colors[i]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer>{dist.map((d, i) => <div className="legend" key={d.name}><i style={{ background: colors[i] }} />{d.name}<b>{d.value}</b></div>)}</div>
    </div>
    <div className="charts">
      <div className="card"><h2>Subscription Growth</h2><ResponsiveContainer width="100%" height={160}><BarChart data={data}><CartesianGrid vertical={false} strokeDasharray="3 3" /><XAxis dataKey="month" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="new" fill="#7D39EB" /><Bar dataKey="lost" fill="#e05b70" /><Bar dataKey="reactivated" fill="#C6FF33" /></BarChart></ResponsiveContainer></div>
      <div className="card insight"><Sparkles /><h2>AI Business Insights</h2><p>{view.churn} abonnés sont résiliés sur {view.total}. Analysez les départs par formule de formation pour identifier les opportunités de fidélisation.</p><button className="primary" onClick={() => go('/ai-assistant')}>View AI Analysis <ArrowUpRight size={16} /></button></div>
    </div>
    <div className="card list-card"><div className="list-toolbar"><h2>Upcoming Expirations</h2></div><div className="scroll-list tablewrap"><table className="data-table"><thead><tr><th>Client</th><th>Plan</th><th>End</th><th className="col-actions">Actions</th></tr></thead><tbody>{expirations.length ? expirations.map(r => <tr key={r.id}><td><div className="person"><span className="avatar sm">{initials(r.name)}</span><b>{r.name}</b></div></td><td>{r.plan}</td><td>{fmt(r.end)}</td><td className="col-actions"><div className="row-actions"><button onClick={() => go('/subscribers/' + r.id)}>Details</button></div></td></tr>) : <tr><td colSpan="4" className="list-empty">No upcoming expirations.</td></tr>}</tbody></table></div></div>
    {analytics && <div className="card"><h2>Calculation details</h2><p>Snapshot retention = (total − churned) / total × 100 = ({view.total} − {view.churn}) / {view.total} × 100 = {view.retention}%. N/A if total is zero. Monthly charts use current status of subscribers started by each month; not historical event reconstruction.</p></div>}
  </section>
}

function People({ rows, m, modal, subs }) {
  const [q, Q] = useState(''), [plan, P] = useState(''), [status, S] = useState(''), [page, G] = useState(0);
  const go = useNavigate();
  const filtered = rows.filter(r => r.name.toLowerCase().includes(q.toLowerCase()) && (!plan || r.plan === plan) && (!status || r.status === status));
  const change = (fn, v) => { fn(v); G(0) };
  return <section className="page-fill">
    <Head title={subs ? 'Subscriptions' : 'Subscribers'} sub={subs ? 'Manage subscription periods and plans.' : 'Manage your subscriber directory.'}>
      <button onClick={() => api.downloadCsv().catch(() => exportCSV(filtered))}><Download size={16} /> Export CSV</button>
      {!subs && <button className="primary" onClick={() => modal({ type: 'add' })}><Plus size={16} /> Add Subscriber</button>}
    </Head>
    <Stats items={subs ? [['Active Subscriptions', m.act], ['Expiring Soon', rows.filter(r => r.status === 'Expiring').length], ['Reactivated', rows.filter(r => r.status === 'Reactivated').length], ['Cancellations', m.churn]] : [['Total', m.total], ['Active', m.act], ['Inactive', m.churn], ['Reactivated', rows.filter(r => r.status === 'Reactivated').length]]} />
    <div className="card list-card">
      <div className="list-toolbar filters">
        <input placeholder="Search by name…" value={q} onChange={e => change(Q, e.target.value)} />
        <select value={plan} onChange={e => change(P, e.target.value)}><option value="">All plans</option>{plans.map(p => <option key={p}>{p}</option>)}</select>
        <select value={status} onChange={e => change(S, e.target.value)}><option value="">All statuses</option>{['Active', 'Expiring', 'Churned', 'Reactivated'].map(s => <option key={s}>{s}</option>)}</select>
      </div>
      <div className="tablewrap">
        <table className="data-table">
          <thead><tr>{['ID', 'Client', 'Plan', 'Start', 'End', 'Status'].map(x => <th key={x}>{x}</th>)}<th className="col-actions">Actions</th></tr></thead>
          <tbody>{filtered.slice(page * 10, page * 10 + 10).length ? filtered.slice(page * 10, page * 10 + 10).map(r => <tr key={r.id}><td className="muted">#{String(r.id).padStart(3, '0')}</td><td><div className="person"><span className="avatar sm">{initials(r.name)}</span><b>{r.name}</b></div></td><td>{r.plan}</td><td>{fmt(r.start)}</td><td>{fmt(r.end)}</td><td>{badge(r.status)}</td><td className="col-actions"><div className="row-actions"><button onClick={() => subs ? modal({ type: 'manage', id: r.id }) : go('/subscribers/' + r.id)}>{subs ? 'Manage' : 'Details'}</button></div></td></tr>) : <tr><td colSpan="7" className="list-empty">No matching subscribers.</td></tr>}</tbody>
        </table>
      </div>
      <div className="pager"><span>{filtered.length} results · Page {page + 1}</span><div className="actions"><button disabled={!page} onClick={() => G(page - 1)}>Previous</button><button disabled={(page + 1) * 10 >= filtered.length} onClick={() => G(page + 1)}>Next</button></div></div>
    </div>
  </section>
}

function Detail({ rows, refresh }) {
  const { id } = useParams();
  const [detail, setDetail] = useState(rows.find(x => x.id === +id) || null);
  useEffect(() => { api.subscriber(id).then(setDetail).catch(() => setDetail(null)); }, [id, rows, refresh]);
  if (!detail) return <section>Subscriber not found.</section>;
  const r = detail;
  return <section className="page-fill">
    <Head title={r.name} sub={'Subscriber #' + r.id} />
    <div className="card"><h2>Personal information</h2><p>{r.email} · {r.phone}</p><h2>Subscription</h2><p>{r.plan} · {fmt(r.start)} — {fmt(r.end)} · {badge(r.status)}</p></div>
    <div className="card"><h2>Customer Timeline</h2><div className="scroll-list">{(r.history || []).map((h, i) => <div className="timeline-item" key={i}><span>{fmt(h.date)}</span><b>{h.event}</b></div>)}{(r.messages || []).map((m, i) => <div className="timeline-item" key={'m' + i}><span>WhatsApp</span><b>{m.from}: {m.text}</b></div>)}</div></div>
  </section>
}

function Cohorts({ rows }) {
  const [selected, set] = useState('All');
  const [cohorts, setCohorts] = useState([]);
  const months = [...new Set(rows.map(r => r.start.slice(0, 7)))].sort();
  useEffect(() => { api.cohorts(selected).then(setCohorts).catch(() => setCohorts([])); }, [selected, rows]);
  return <section className="page-fill">
    <Head title="Cohort Analysis" sub="Explore retention by subscription start month." />
    <div className="card list-card">
      <div className="list-toolbar"><h2>Cohort Retention Heatmap</h2><select value={selected} onChange={e => set(e.target.value)}><option>All</option>{months.map(m => <option key={m}>{m}</option>)}</select></div>
      <div className="tablewrap"><table className="data-table"><thead><tr><th>Cohort</th><th>New</th><th>Reactivated</th>{[0, 1, 2, 3].map(i => <th key={i}>Month {i}</th>)}</tr></thead><tbody>{cohorts.map(row => <tr key={row.cohort}><td>{row.cohort}</td><td>{row.new}</td><td>{row.reactivated}</td>{row.months.map((pct, i) => <td key={i} style={{ background: pct !== null ? `rgba(125,57,235,${pct / 100})` : undefined, color: pct > 55 ? 'white' : undefined }}>{pct !== null ? pct + '%' : '—'}</td>)}</tr>)}</tbody></table></div>
      <p style={{ padding: '0 18px 16px' }}>Reactivated subscribers are counted separately. Historical retention is estimated from current records.</p>
    </div>
  </section>
}

function WhatsApp({ rows, connected, setConnected, notify, refresh }) {
  const [id, I] = useState(rows[0]?.id), [q, Q] = useState(''), [draft, D] = useState('');
  useEffect(() => { if (!id && rows[0]) I(rows[0].id); }, [rows, id]);
  const r = rows.find(x => x.id === id);
  const send = async () => {
    if (!r || !draft.trim() || !connected) return;
    try {
      await api.sendMessage(id, draft.trim());
      D('');
      await refresh();
    } catch (err) {
      notify(err.message);
    }
  };
  return <section className="whatsapp page-fill">
    <Head title="WhatsApp Center" sub="Local conversation demo."><button onClick={() => setConnected(!connected)}>{connected ? 'Disconnect' : 'Connect demo'}</button></Head>
    <div className="card"><p>Session: {connected ? 'Connected (demo)' : 'Disconnected'}</p></div>
    <div className="inbox card">
      <div className="inbox-list">
        <h2>Conversations</h2>
        <input placeholder="Search…" value={q} onChange={e => Q(e.target.value)} />
        <div className="conversation-list">{rows.filter(x => x.name.toLowerCase().includes(q.toLowerCase())).map(x => <button className={'conversation' + (x.id === id ? ' active' : '')} key={x.id} onClick={() => { I(x.id); D('') }}><span className="avatar sm">{initials(x.name)}</span><div><b>{x.name}</b><small>{x.messages.at(-1)?.text || 'No messages'}</small></div></button>)}</div>
      </div>
      <div className="inbox-chat">
        <h2>{r?.name}</h2>
        <div className="messages">{r?.messages.map((m, i) => <p key={i} className={'bubble ' + m.from}>{m.text}</p>)}</div>
        <button disabled={!connected} onClick={() => D(`Bonjour ${r?.name}, votre abonnement ${r?.plan} expire le ${fmt(r?.end)}. Comment puis-je vous aider ?`)}><Sparkles size={16} /> AI Reply (demo)</button>
        <form onSubmit={e => { e.preventDefault(); send() }} className="actions"><input value={draft} onChange={e => D(e.target.value)} placeholder="Review and edit reply…" /><button className="primary" disabled={!connected || !draft.trim()}><Send size={16} /> Send</button></form>
      </div>
      <div className="inbox-client">
        <h2>Client</h2>
        <p>{r?.name}</p>
        <p>{r?.phone}</p>
        <p>{r?.plan} · {r?.status}</p>
        <p>Expires {fmt(r?.end)}</p>
      </div>
    </div>
  </section>
}

function AI({ m, notify }) {
  const [q, Q] = useState(''), [msgs, M] = useState([]);
  const ask = async s => {
    if (!s.trim()) return;
    try {
      const result = await api.ask(s);
      M(old => [...old, { q: result.question, a: result.answer }]);
      Q('');
    } catch (err) {
      notify(err.message);
    }
  };
  return <section className="page-fill">
    <Head title="Sublytic AI" sub="Your intelligent retention assistant" />
    <div className="charts">
      <div className="card">
        <h2>Conversation</h2>
        <p>Based on your subscription data · Demo</p>
        <div className="chat-log">{msgs.map((x, i) => <div key={i}><b>{x.q}</b><p>{x.a}</p></div>)}</div>
        {['Analyze my retention performance.', 'Which customers are at risk of churn?', 'How can I improve retention?'].map(s => <button className="suggest" key={s} onClick={() => ask(s)}>{s}</button>)}
        <form onSubmit={e => { e.preventDefault(); ask(q) }}><input placeholder="Ask a question…" value={q} onChange={e => Q(e.target.value)} /><button className="primary">Send</button></form>
      </div>
      <div className="card insight"><h2>Context Panel</h2><p>{m.total} subscribers</p><p>{m.act} active · {m.churn} churned</p><p>Snapshot: December 2026</p></div>
    </div>
  </section>
}

function Reports({ rows, notify }) {
  const [reminders, setReminders] = useState([]);
  useEffect(() => { api.reminders().then(setReminders).catch(() => setReminders([])); }, [rows]);
  return <section className="page-fill">
    <Head title="Reports & Automation" sub="Export data and configure reminders." />
    <div className="card"><h2>Subscriber report</h2><button className="primary" onClick={() => api.downloadCsv().catch(err => notify(err.message))}><Download size={16} /> Export CSV</button><p>Excel can open the CSV export.</p></div>
    <div className="card list-card"><div className="list-toolbar"><div><h2>Reminder Settings</h2><p>Upcoming expirations · local preview</p></div></div><div className="scroll-list tablewrap"><table className="data-table"><thead><tr><th>Client</th><th>Expiration</th><th>Rappel</th></tr></thead><tbody>{reminders.length ? reminders.map(r => <tr key={r.id}><td><div className="person"><span className="avatar sm">{initials(r.name)}</span><b>{r.name}</b></div></td><td>{fmt(r.end)}</td><td>{r.reminder || '7 days before'}</td></tr>) : <tr><td colSpan="3" className="list-empty">No upcoming expirations.</td></tr>}</tbody></table></div></div>
  </section>
}

function Modal({ value, close, rows, reminders = [], notify, refresh, planDetails }) {
  const go = useNavigate();
  const r = rows.find(x => x.id === value.id);
  const [name, N] = useState(''), [email, E] = useState(''), [phone, P] = useState(''), [plan, L] = useState(r?.plan || 'Basic'), [end, D] = useState(r?.end || '2027-01-31'), [action, A] = useState('Change Plan');
  const submit = async e => {
    e.preventDefault();
    if ((value.type === 'add' || action === 'Renew') && end < new Date().toISOString().slice(0, 10)) { notify('La date de fin doit être future'); return }
    try {
      if (value.type === 'add') await api.createSubscriber({ name, email, phone, plan, end });
      else if (r) await api.manageSubscriber(r.id, { action, plan, end });
      await refresh();
      notify('Changes saved');
      close();
    } catch (err) {
      notify(err.message);
    }
  };
  const info = planDetails[plan] || defaultPlanDetails[plan];
  return <div className="overlay" onClick={close}><div className="dialog card" onClick={e => e.stopPropagation()}><button className="close" onClick={close}><X size={18} /></button>{['add', 'manage'].includes(value.type) ? <form onSubmit={submit}><h2>{value.type === 'add' ? 'Add Subscriber' : 'Manage Subscription'}</h2>{value.type === 'add' ? <><label>Name<input required value={name} onChange={e => N(e.target.value)} /></label><label>Email<input type="email" required value={email} onChange={e => E(e.target.value)} /></label><label>Phone<input required value={phone} onChange={e => P(e.target.value)} /></label></> : <><p>{r?.name}</p><label>Action<select value={action} onChange={e => A(e.target.value)}>{['Change Plan', 'Renew', 'Cancel Subscription'].map(a => <option key={a}>{a}</option>)}</select></label></>}<label>Plan<select value={plan} onChange={e => L(e.target.value)}>{plans.map(p => <option key={p}>{p}</option>)}</select></label><p className="plan-info">{info.description} · {info.price} DH / mois</p><label>Expiration<input required type="date" value={end} onChange={e => D(e.target.value)} /></label><div className="actions"><button type="button" onClick={close}>Cancel</button><button className="primary">Confirm</button></div></form> : value.type === 'notifications' ? <><h2>Notifications</h2><p>{reminders.length ? `${reminders.length} abonnement${reminders.length > 1 ? 's' : ''} expire${reminders.length > 1 ? 'nt' : ''} dans les 7 jours.` : 'Aucune expiration proche.'}</p><div className="notice-list">{reminders.map(item => <button className="notice-item" key={item.id} onClick={() => { close(); go('/subscribers/' + item.id); }}><span className="avatar sm">{initials(item.name)}</span><div><b>{item.name}</b><small>Expire le {fmt(item.end)} · {item.reminder || '7 days before'}</small></div></button>)}</div><button onClick={close}>Close</button></> : <><h2>Help & Support</h2><p>Sublytic demo: use the sidebar to explore your workspace.</p><button onClick={close}>Close</button></>}</div></div>
}

createRoot(document.getElementById('root')).render(<BrowserRouter><App /></BrowserRouter>);
