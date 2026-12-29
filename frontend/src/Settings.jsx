import React, { useEffect, useRef, useState } from 'react';
import { QrCode, Save } from 'lucide-react';
import { api } from './api';

const SESSION_LABEL = {
  offline: 'Moteur WhatsApp arrêté',
  disconnected: 'WhatsApp non connecté',
  connecting: 'Connexion en cours…',
  qr: 'Scannez le QR code avec WhatsApp',
  authenticated: 'QR code accepté, connexion en cours…',
};

export default function Settings({ notify }) {
  return <section className="settings-page">
    <div className="head">
      <div><h1>Settings</h1><p>Connexion WhatsApp, jeton IA et réglages de l’assistant.</p></div>
    </div>
    <WhatsAppSettings notify={notify} />
    <AISettings notify={notify} />
    <div className="card">
      <h2>Espace</h2>
      <p>SmartAbo · Formation en ligne · Admin<br />Mode : API FastAPI · PostgreSQL</p>
    </div>
  </section>;
}

function WhatsAppSettings({ notify }) {
  const [session, setSession] = useState({ state: 'offline', isReady: false });
  const [showQr, setShowQr] = useState(false);
  const ready = !!session.isReady;
  const linking = ['qr', 'connecting', 'authenticated'].includes(session.state);
  const pendingLink = useRef(false);

  useEffect(() => {
    let stop = false;
    const poll = () => api.whatsappStatus().then(s => { if (!stop) setSession(s); }).catch(() => {});
    poll();
    const timer = setInterval(poll, 1500);
    return () => { stop = true; clearInterval(timer); };
  }, []);

  useEffect(() => {
    if (ready && pendingLink.current) {
      pendingLink.current = false;
      setShowQr(false);
      notify('WhatsApp connecté. Les nouveaux messages seront enregistrés.');
    }
  }, [ready]);

  const connect = async () => {
    pendingLink.current = true;
    setShowQr(true);
    if (linking) return;
    setSession(s => ({ ...s, state: 'connecting', error: null }));
    try { setSession(await api.whatsappConnect()); }
    catch (err) { setSession({ state: 'offline', isReady: false, error: err.message }); }
  };

  const disconnect = async logout => {
    try {
      setSession(logout ? await api.whatsappLogout() : await api.whatsappDisconnect());
      setShowQr(false);
    } catch (err) { notify(err.message); }
  };

  const label = ready
    ? 'Connecté' + (session.phoneNumber ? ' · ' + session.phoneNumber : '')
    : SESSION_LABEL[session.state] || session.state;

  return <div className="card">
    <h2>WhatsApp</h2>
    <p><span className={'dot ' + (ready ? '' : 'off')} /> {label}</p>
    {session.error && <small className="admin-error">{session.error}</small>}
    <p>Connectez le numéro, déconnectez la session en cours, ou déliez le compte pour scanner un nouveau QR code. Les contacts importés restent enregistrés.</p>
    <div className="actions">
      {ready ? <>
        <button onClick={() => disconnect(false)}>Disconnect</button>
        <button onClick={() => window.confirm('Délier ce compte WhatsApp ? Les contacts importés restent enregistrés.') && disconnect(true)}>Logout</button>
      </> : <button className="primary" onClick={connect}><QrCode size={16} /> {linking ? 'Afficher le QR code' : 'Connecter WhatsApp'}</button>}
    </div>
    {showQr && !ready && <div className="overlay" onClick={() => setShowQr(false)}>
      <div className="card wa-qr-dialog" role="dialog" aria-label="QR code WhatsApp" onClick={e => e.stopPropagation()}>
        <h2>Lier votre WhatsApp</h2>
        {session.qrImage ? <img className="wa-qr" src={session.qrImage} alt="QR code WhatsApp" />
          : <div className="wa-qr wa-qr-wait">{session.state === 'authenticated' ? 'QR code accepté. Patientez pendant la connexion…' : session.error || (linking ? 'Génération du QR code…' : 'Session arrêtée.')}</div>}
        {session.qrImage && <small>Le code se renouvelle tout seul. Scannez celui affiché à l’écran.</small>}
        {session.qrImage && session.error && <small className="admin-error">{session.error}</small>}
        <ol>
          <li>Ouvrez WhatsApp sur votre téléphone.</li>
          <li>Allez dans <b>Appareils connectés</b>.</li>
          <li>Touchez <b>Connecter un appareil</b> et scannez ce code.</li>
        </ol>
        <div className="actions">
          {linking ? <button onClick={() => disconnect(false)}>Annuler</button> : <button className="primary" onClick={connect}>Réessayer</button>}
          <button onClick={() => setShowQr(false)}>Fermer</button>
        </div>
      </div>
    </div>}
  </div>;
}

function AISettings({ notify }) {
  const [config, setConfig] = useState(null);
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  useEffect(() => {
    api.aiSettings().then(data => {
      setConfig(data);
      setBaseUrl(data.api_base_url || '');
    }).catch(err => notify(err.message));
  }, []);
  if (!config) return <div className="card">Chargement des réglages IA…</div>;
  const set = (key, value) => setConfig(c => ({ ...c, [key]: value }));
  const provider = config.providers.find(p => p.id === config.provider);

  const save = async e => {
    e.preventDefault();
    const body = {
      provider: config.provider,
      model: config.model,
      system_prompt: config.system_prompt,
      context_window: Number(config.context_window),
      auto_reply: config.auto_reply,
      api_base_url: baseUrl,
    };
    if (apiKey.trim()) body.api_key = apiKey.trim();
    try {
      const saved = await api.updateAiSettings(body);
      setConfig(saved);
      setBaseUrl(saved.api_base_url || '');
      setApiKey('');
      notify('Réglages IA enregistrés');
    } catch (err) { notify(err.message); }
  };

  return <div className="card wa-ai">
    <form className="wa-form" onSubmit={save}>
      <h2>Assistant IA</h2>
      <p>{config.configured ? 'Le jeton IA est enregistré. L’assistant et les réponses WhatsApp utilisent cette API.' : 'Aucun jeton IA actif. Collez la clé, choisissez le fournisseur, puis enregistrez.'}</p>
      <div className="wa-row">
        <label>Fournisseur<select value={config.provider} onChange={e => setConfig(c => ({ ...c, provider: e.target.value, model: '' }))}>{config.providers.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
        <label>Modèle<input value={config.model} disabled={config.provider === 'demo'} onChange={e => set('model', e.target.value)} placeholder={provider?.model || '—'} /></label>
        <label>Messages de contexte<input type="number" min={2} max={50} value={config.context_window} onChange={e => set('context_window', e.target.value)} /></label>
      </div>
      <label>Jeton IA
        <input type="password" autoComplete="off" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder={config.has_api_key ? 'Jeton déjà enregistré. Laissez vide pour le conserver.' : 'Collez le jeton de l’API'} />
      </label>
      <small>{config.has_api_key ? 'Un jeton est déjà enregistré. Il n’est jamais réaffiché.' : 'Le jeton reste privé et n’est pas affiché après l’enregistrement.'}</small>
      <label>URL de l’API <span className="muted">optionnel</span>
        <input value={baseUrl} onChange={e => setBaseUrl(e.target.value)} placeholder="Laisser vide pour l’URL du fournisseur" />
      </label>
      <label>Consignes<textarea rows={5} value={config.system_prompt} onChange={e => set('system_prompt', e.target.value)} /></label>
      <label className="wa-check"><input type="checkbox" checked={config.auto_reply} onChange={e => set('auto_reply', e.target.checked)} /> Répondre automatiquement aux messages reçus</label>
      <small>La réponse automatique ne s’active qu’avec une API IA configurée, et seulement pour un numéro déjà enregistré comme abonné. Les autres messages reçus sur ce WhatsApp restent sans réponse automatique. Après la réponse, le conseiller continue.</small>
      <div className="actions"><button className="primary"><Save size={16} /> Enregistrer</button></div>
    </form>
  </div>;
}
