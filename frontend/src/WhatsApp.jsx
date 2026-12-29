import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Send, Sparkles, Trash2, Save, Pause, Play, X, Upload, Plus } from 'lucide-react';
import { api } from './api';

const initials = n => n.split(' ').map(x => x[0]).join('').slice(0, 2).toUpperCase();
const TABS = ['Conversations', 'Contacts WhatsApp', 'Campagnes'];
const CAMPAIGN_STATUS = { draft: 'Brouillon', active: 'En cours', paused: 'En pause', completed: 'Terminée', cancelled: 'Annulée' };
const CAMPAIGN_BADGE = { draft: 'reactivated', active: 'active', paused: 'expiring', completed: 'paid', cancelled: 'churned' };
const MESSAGE_STATUS = { sent: 'Envoyé', delivered: 'Livré', read: 'Lu', failed: 'Échec', queued: 'En attente', pending: 'Prévu', cancelled: 'Annulé' };
const INTENTS = { cancellation: 'Résiliation', renewal: 'Renouvellement', payment: 'Paiement', upgrade: 'Changement de formule', support: 'Assistance', question: 'Question', other: 'Autre' };
const TYPES = { reminder: 'Rappel', promotion: 'Promotion', newsletter: 'Newsletter', welcome: 'Bienvenue', survey: 'Sondage', other: 'Autre' };
const VARIABLES = ['{prenom}', '{nom}', '{formule}', '{expiration}', '{prix}'];

export default function WhatsApp({ rows, connected, notify, refresh }) {
  const [tab, setTab] = useState(TABS[0]);
  const [session, setSession] = useState({ state: 'offline', isReady: false });
  const [live, setLive] = useState(false);
  const ready = !!session.isReady;
  const useLive = live && ready;

  useEffect(() => {
    let stop = false;
    const poll = () => api.whatsappStatus().then(s => { if (!stop) setSession(s); }).catch(() => {});
    poll();
    const timer = setInterval(poll, 1500);
    return () => { stop = true; clearInterval(timer); };
  }, []);

  useEffect(() => { if (!ready) setLive(false); }, [ready]);

  const sessionLabel = {
    offline: 'Moteur WhatsApp arrêté',
    disconnected: 'WhatsApp non connecté',
    connecting: 'Connexion en cours…',
    qr: 'Scannez le QR code avec WhatsApp',
    authenticated: 'QR code accepté, connexion en cours…',
    ready: 'Connecté' + (session.phoneNumber ? ' · ' + session.phoneNumber : ''),
  }[session.state] || session.state;

  return <section className="whatsapp page-fill">
    <div className="head">
      <div><h1>WhatsApp Center</h1><p>Conversations, envois groupés et réponses automatiques.</p></div>
      <div className="actions">
        <Link className="button" to="/settings">Connexion et IA</Link>
      </div>
    </div>
    <div className="card wa-session">
      <p><span className={'dot ' + (ready ? '' : 'off')} /> Session : {sessionLabel}</p>
      {session.state !== 'offline' && session.error && <small className="admin-error">{session.error}</small>}
      {!ready && <Link to="/settings">Connecter WhatsApp dans Settings</Link>}
      <label className="wa-check">
        <input type="checkbox" checked={useLive} disabled={!ready} onChange={e => setLive(e.target.checked)} />
        Envoi réel {useLive ? '' : '(mode démo)'}
      </label>
      {useLive && <small className="admin-error">Les messages partiront vers les numéros enregistrés. Vérifiez qu’il ne s’agit pas des données de démonstration.</small>}
    </div>
    <div className="actions admin-tabs">
      {TABS.map(t => <button key={t} className={tab === t ? 'primary' : ''} onClick={() => setTab(t)}>{t}</button>)}
    </div>
    {tab === 'Conversations' && <Inbox ready={ready} notify={notify} />}
    {tab === 'Contacts WhatsApp' && <Contacts ready={ready} notify={notify} />}
    {tab === 'Campagnes' && <Campaigns connected={connected} live={useLive} notify={notify} refresh={refresh} />}
  </section>;
}

function Contacts({ ready, notify }) {
  const [contacts, setContacts] = useState(null);
  const [id, setId] = useState(null), [q, setQ] = useState('');
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState(''), [summary, setSummary] = useState(''), [busy, setBusy] = useState(false);
  const [name, setName] = useState(''), [phone, setPhone] = useState('');
  const file = useRef(null);
  const log = useRef(null);
  const c = contacts?.find(x => x.id === id);

  const load = () => api.contacts().then(list => {
    setContacts(list);
    setId(current => current && list.some(item => item.id === current) ? current : list[0]?.id || null);
  }).catch(err => notify(err.message));
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!ready) return;
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, [ready]);
  useEffect(() => {
    if (!id) return;
    let stop = false;
    api.contactMessages(id).then(list => { if (!stop) setMessages(list); }).catch(() => {});
    return () => { stop = true; };
  }, [id, c?.last_message_at]);
  useEffect(() => { setSummary(c?.summary || ''); setDraft(''); }, [id]);
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages]);

  const send = async e => {
    e.preventDefault();
    if (!c || !draft.trim() || busy) return;
    setBusy(true);
    try {
      await api.sendContactMessage(id, draft.trim());
      setDraft('');
      setMessages(await api.contactMessages(id));
      await load();
    } catch (err) { notify(err.message); }
    setBusy(false);
  };

  const save = async () => {
    try {
      const next = await api.updateContact(id, { summary });
      setContacts(list => list.map(x => x.id === id ? { ...x, summary: next.summary } : x));
      notify('Contexte enregistré');
    } catch (err) { notify(err.message); }
  };

  const addOne = async e => {
    e.preventDefault();
    try {
      const created = await api.createContact({ name: name.trim(), phone: phone.trim() });
      setName('');
      setPhone('');
      await load();
      setId(created.id);
      notify('Contact enregistré');
    } catch (err) { notify(err.message); }
  };

  const addFile = async e => {
    const chosen = e.target.files?.[0];
    e.target.value = '';
    if (!chosen) return;
    try {
      const result = await api.importContacts(chosen);
      await load();
      notify(`${result.added} contact(s) enregistré(s)` + (result.skipped ? `, ${result.skipped} ligne(s) ignorée(s)` : ''));
    } catch (err) { notify(err.message); }
  };

  if (!contacts) return <div className="card wa-ai">Chargement…</div>;

  const term = q.toLowerCase();
  return <div className="inbox card wa-contacts">
    <div className="inbox-list">
      <h2>Contacts ({contacts.length})</h2>
      <form className="wa-add" onSubmit={addOne}>
        <input value={name} onChange={e => setName(e.target.value)} placeholder="Nom" required />
        <input value={phone} onChange={e => setPhone(e.target.value)} placeholder="Téléphone" required />
        <button className="primary"><Plus size={16} /> Ajouter</button>
      </form>
      <div className="actions wa-add-actions">
        <button type="button" onClick={() => file.current?.click()}><Upload size={16} /> CSV / Excel</button>
        <input ref={file} type="file" accept=".csv,.xlsx" hidden onChange={addFile} />
      </div>
      <small>Colonnes attendues : nom et téléphone. Les contacts restent enregistrés après la déconnexion.</small>
      <input placeholder="Rechercher un contact…" value={q} onChange={e => setQ(e.target.value)} />
      <div className="conversation-list">{contacts.filter(x => x.name.toLowerCase().includes(term) || x.phone.includes(term)).map(x => <button className={'conversation' + (x.id === id ? ' active' : '')} key={x.id} onClick={() => setId(x.id)}><span className="avatar sm">{initials(x.name)}</span><div><b>{x.name}</b><small>{x.last_message || x.phone || 'Aucun message'}</small></div></button>)}</div>
    </div>
    <div className="inbox-chat">
      <h2>{c?.name}</h2>
      <div className="messages" ref={log}>
        {messages.length === 0 && <p className="list-empty">Aucun message pour ce contact. Les échanges sont enregistrés à partir de la connexion WhatsApp.</p>}
        {messages.map(m => <div key={m.id} className={'bubble ' + m.from}>{m.text}<small>{new Date(m.created_at + 'Z').toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</small></div>)}
      </div>
      <form onSubmit={send} className="actions"><input value={draft} disabled={!ready} onChange={e => setDraft(e.target.value)} placeholder={ready ? 'Écrire un message WhatsApp…' : 'Connectez WhatsApp pour répondre'} /><button className="primary" disabled={!ready || !draft.trim() || busy}><Send size={16} /> Send</button></form>
    </div>
    <div className="inbox-client scroll-list">
      <h2>Contact</h2>
      <p>{c?.name}</p>
      <p>{c?.phone || 'Numéro masqué'}</p>
      <p>{c?.subscriber_id ? 'Abonné SmartAbo #' + c.subscriber_id : 'Non abonné'}</p>
      <div className="wa-context">
        <h2>Contexte</h2>
        <p>Intention : <b>{INTENTS[c?.intent] || '—'}</b></p>
        <small>Les derniers messages sont enregistrés automatiquement pour l’IA.</small>
        <textarea rows={5} value={summary} onChange={e => setSummary(e.target.value)} placeholder="Les derniers messages apparaîtront ici…" />
        <button onClick={save}><Save size={14} /> Enregistrer</button>
        <label className="wa-check"><input type="checkbox" checked={!!c?.auto_reply} onChange={e => api.updateContact(id, { auto_reply: e.target.checked }).then(() => load()).catch(err => notify(err.message))} /> Réponse automatique</label>
        {c && !c.auto_reply && <small>L’IA a répondu ou un conseiller a repris. La suite se fait à la main.</small>}
      </div>
    </div>
  </div>;
}

function Inbox({ ready, notify }) {
  const [contacts, setContacts] = useState([]);
  const [id, setId] = useState(null), [q, setQ] = useState(''), [draft, setDraft] = useState('');
  const [messages, setMessages] = useState([]);
  const [summary, setSummary] = useState('');
  const [busy, setBusy] = useState(false);
  const log = useRef(null);
  const c = contacts.find(x => x.id === id);

  const load = () => api.contacts().then(list => {
    setContacts(list);
    setId(current => current && list.some(item => item.id === current) ? current : list[0]?.id || null);
  }).catch(err => notify(err.message));

  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!ready) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [ready]);
  useEffect(() => {
    if (!id) { setMessages([]); return; }
    let stop = false;
    api.contactMessages(id).then(list => { if (!stop) setMessages(list); }).catch(() => {});
    return () => { stop = true; };
  }, [id, c?.last_message_at]);
  useEffect(() => { setSummary(c?.summary || ''); setDraft(''); }, [id]);
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages]);

  const send = async () => {
    if (!c || !draft.trim() || !ready || busy) return;
    setBusy(true);
    try {
      await api.sendContactMessage(id, draft.trim());
      setDraft('');
      setMessages(await api.contactMessages(id));
      await load();
    } catch (err) { notify(err.message); }
    setBusy(false);
  };

  const suggest = async () => {
    if (!c || busy) return;
    setBusy(true);
    try {
      const reply = await api.contactAiReply(id);
      setDraft(reply.text);
    } catch (err) { notify(err.message); }
    setBusy(false);
  };

  const save = async body => {
    try {
      const next = await api.updateContact(id, body);
      setContacts(list => list.map(x => x.id === id ? { ...x, ...next } : x));
      if (body.summary !== undefined) notify('Contexte enregistré');
    } catch (err) { notify(err.message); }
  };

  const term = q.toLowerCase();
  return <div className="inbox card">
    <div className="inbox-list">
      <h2>Conversations</h2>
      <input placeholder="Rechercher…" value={q} onChange={e => setQ(e.target.value)} />
      <div className="conversation-list">
        {contacts.length === 0 && <p className="list-empty">Ajoutez un contact réel pour commencer.</p>}
        {contacts.filter(x => x.name.toLowerCase().includes(term) || (x.phone || '').includes(term)).map(x => <button className={'conversation' + (x.id === id ? ' active' : '')} key={x.id} onClick={() => setId(x.id)}><span className="avatar sm">{initials(x.name)}</span><div><b>{x.name}</b><small>{x.last_message || x.phone || 'Aucun message'}</small></div></button>)}
      </div>
    </div>
    <div className="inbox-chat">
      <h2>{c?.name || 'Conversations'}</h2>
      <div className="messages" ref={log}>
        {c && messages.length === 0 && <p className="list-empty">Aucun message pour ce contact.</p>}
        {messages.map(m => <div key={m.id} className={'bubble ' + m.from}>{m.text}<small>{new Date(m.created_at + 'Z').toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</small></div>)}
      </div>
      <button disabled={!c || busy} onClick={suggest}><Sparkles size={16} /> AI Reply</button>
      <form onSubmit={e => { e.preventDefault(); send() }} className="actions"><input value={draft} disabled={!ready} onChange={e => setDraft(e.target.value)} placeholder={ready ? 'Écrire un message WhatsApp…' : 'Connectez WhatsApp pour répondre'} /><button className="primary" disabled={!ready || !draft.trim() || busy}><Send size={16} /> Send</button></form>
    </div>
    <div className="inbox-client scroll-list">
      <h2>Contact</h2>
      <p>{c?.name}</p>
      <p>{c?.phone}</p>
      <p>{c?.subscriber_id ? 'Abonné SmartAbo #' + c.subscriber_id : 'Contact WhatsApp'}</p>
      {c && <div className="wa-context">
        <h2>Contexte</h2>
        <p>Intention : <b>{INTENTS[c.intent] || '—'}</b></p>
        <small>Les derniers messages sont enregistrés automatiquement pour l’IA.</small>
        <textarea rows={5} value={summary} onChange={e => setSummary(e.target.value)} placeholder="Les derniers messages apparaîtront ici…" />
        <button onClick={() => save({ summary })}><Save size={14} /> Enregistrer</button>
        <label className="wa-check"><input type="checkbox" checked={!!c.auto_reply} onChange={e => save({ auto_reply: e.target.checked })} /> Réponse automatique</label>
        {!c.auto_reply && <small>L’IA a répondu ou un conseiller a repris. La suite se fait à la main.</small>}
      </div>}
    </div>
  </div>;
}

function Campaigns({ connected, live, notify, refresh }) {
  const empty = { name: '', message: '', type: 'reminder', template_id: '' };
  const [form, setForm] = useState(empty);
  const [templates, setTemplates] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (key, value) => setForm(f => ({ ...f, [key]: value }));
  const audience = contacts;
  const running = campaigns.some(c => c.status === 'active');

  const load = () => api.campaigns().then(setCampaigns).catch(err => notify(err.message));
  useEffect(() => { load(); api.templates().then(setTemplates).catch(() => {}); api.contacts().then(setContacts).catch(() => {}); }, []);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => {
      api.campaigns().then(list => {
        setCampaigns(list);
        if (!list.some(c => c.status === 'active')) refresh().catch(() => {});
      }).catch(() => {});
    }, 1500);
    return () => clearInterval(timer);
  }, [running]);

  const pickTemplate = value => {
    const t = templates.find(x => String(x.id) === value);
    setForm(f => t ? { ...f, template_id: value, message: t.message, type: t.category, name: f.name || t.name } : { ...f, template_id: '' });
  };

  const saveTemplate = async () => {
    try {
      const t = await api.createTemplate({ name: form.name, category: form.type, message: form.message });
      setTemplates([...templates, t]);
      set('template_id', String(t.id));
      notify('Modèle enregistré');
    } catch (err) { notify(err.message); }
  };

  const confirmLive = count => !live || window.confirm(`Envoyer un vrai message WhatsApp à ${count} contact(s) ?`);

  const create = async launch => {
    if (launch && !confirmLive(audience.length)) return;
    setBusy(true);
    try {
      const c = await api.createCampaign({
        ...form,
        template_id: form.template_id ? Number(form.template_id) : null,
      });
      if (launch) await api.launchCampaign(c.id, live);
      setForm(empty);
      notify(launch ? 'Campagne lancée' : 'Brouillon enregistré');
    } catch (err) { notify(err.message); }
    await load();
    setBusy(false);
  };

  const act = async fn => {
    try { await fn(); } catch (err) { notify(err.message); }
    await load();
    refresh().catch(() => {});
  };

  const valid = form.name.trim().length >= 2 && form.message.trim() && audience.length > 0;

  return <div className="inbox card wa-campaigns">
    <form className="wa-form scroll-list" onSubmit={e => { e.preventDefault(); create(true) }}>
      <div className="wa-campaign-head"><h2>Nouvelle campagne</h2><small>{audience.length} destinataire(s)</small></div>
      <label>Nom<input value={form.name} onChange={e => set('name', e.target.value)} placeholder="Rappel de décembre" /></label>
      <div className="wa-row">
        <label>Modèle<select value={form.template_id} onChange={e => pickTemplate(e.target.value)}><option value="">Aucun</option>{templates.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>
        <label>Type<select value={form.type} onChange={e => set('type', e.target.value)}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      </div>
      <small>La campagne part vers les contacts WhatsApp enregistrés.</small>
      <label>Message<textarea rows={4} maxLength={4096} value={form.message} onChange={e => set('message', e.target.value)} placeholder="Bonjour {prenom}, …" /></label>
      <div className="wa-vars">{VARIABLES.map(v => <button type="button" key={v} onClick={() => set('message', form.message + v)}>{v}</button>)}</div>
      <div className="actions">
        <button className="primary" disabled={!valid || !connected || busy}><Send size={16} /> {live ? 'Envoyer' : 'Envoyer (démo)'}</button>
        <button type="button" disabled={!valid || busy} onClick={() => create(false)}>Brouillon</button>
        <button type="button" disabled={form.name.trim().length < 2 || !form.message.trim()} onClick={saveTemplate}><Save size={14} /> Modèle</button>
      </div>
    </form>
    <div>
      <h2>Campagnes</h2>
      <div className="scroll-list">
        {campaigns.length === 0 && <p className="list-empty">Aucune campagne pour le moment.</p>}
        {campaigns.map(c => <div className="wa-campaign" key={c.id}>
          <div className="wa-campaign-head">
            <button className="wa-link" onClick={() => detail?.id === c.id ? setDetail(null) : api.campaign(c.id).then(setDetail).catch(err => notify(err.message))}><b>{c.name}</b></button>
            <span className={'badge ' + CAMPAIGN_BADGE[c.status]}>{CAMPAIGN_STATUS[c.status]}</span>
          </div>
          <small>{c.audience} · {c.total} destinataire(s) · {c.mode === 'live' ? 'Réel' : 'Démo'}</small>
          <div className="wa-progress"><i style={{ width: c.progress + '%' }} /></div>
          <small>{c.sent} envoyé(s) · {c.delivered} livré(s) · {c.read} lu(s) · {c.failed} échec(s)</small>
          <div className="row-actions">
            {c.status === 'draft' && <button className="primary" disabled={!connected} onClick={() => confirmLive(c.total) && act(() => api.launchCampaign(c.id, live))}><Play size={14} /> Lancer</button>}
            {c.status === 'active' && <button onClick={() => act(() => api.campaignAction(c.id, 'pause'))}><Pause size={14} /> Pause</button>}
            {c.status === 'paused' && <button disabled={!connected} onClick={() => (c.mode !== 'live' || window.confirm('Reprendre l’envoi réel ?')) && act(() => api.campaignAction(c.id, 'resume'))}><Play size={14} /> Reprendre</button>}
            {['draft', 'active', 'paused'].includes(c.status) && <button onClick={() => act(() => api.campaignAction(c.id, 'cancel'))}><X size={14} /> Annuler</button>}
            {c.status !== 'active' && <button aria-label="Supprimer la campagne" onClick={() => act(() => api.deleteCampaign(c.id))}><Trash2 size={14} /></button>}
          </div>
          {detail?.id === c.id && <div className="wa-recipients">{detail.recipients.map(x => <div className="line" key={x.contact_id || x.subscriber_id}><span>{x.name}</span><span title={x.error || ''}>{MESSAGE_STATUS[x.status] || x.status}</span></div>)}</div>}
        </div>)}
      </div>
    </div>
  </div>;
}
