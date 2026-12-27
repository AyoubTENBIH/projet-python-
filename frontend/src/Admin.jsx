import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from './api';
import { plans, exportCSV } from './data';

const today = () => new Date().toISOString().slice(0, 10);
const money = n => Number(n).toLocaleString('fr-FR') + ' DH';
const initials = n => n.split(' ').map(x => x[0]).join('').slice(0, 2).toUpperCase();
const person = name => <div className="person"><span className="avatar sm">{initials(name || '?')}</span><b>{name || '—'}</b></div>;
const badge = s => <span className={'badge ' + s.toLowerCase()}>{s}</span>;

export default function Admin({ rows, modal, notify, refresh, planDetails }) {
  const go = useNavigate();
  const [tab, setTab] = useState('Vue générale');
  const [payments, setPayments] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [prices, setPrices] = useState({});
  const [logs, setLogs] = useState([]);
  const [summary, setSummary] = useState({ received: 0, balance_due: 0, expiring_7_days: 0, subscribers: 0 });
  const [id, setId] = useState('');
  const [invoiceId, setInvoiceId] = useState('');
  const [amount, setAmount] = useState('');
  const [due, setDue] = useState('');
  const [method, setMethod] = useState('Espèces');
  const [plan, setPlan] = useState(plans[0]);
  const [price, setPrice] = useState('');
  const [q, setQ] = useState('');
  const [scenario, setScenario] = useState('');
  const [count, setCount] = useState('10');
  const [error, setError] = useState('');
  const [simulation, setSimulation] = useState(null);

  const loadAdmin = async () => {
    const [nextInvoices, nextPayments, nextPlans, nextLogs, nextSummary] = await Promise.all([
      api.invoices(),
      api.payments(),
      api.plans(),
      api.journal(),
      api.summary(),
    ]);
    setInvoices(nextInvoices);
    setPayments(nextPayments);
    setPrices(Object.fromEntries(nextPlans.map(item => [item.name, Number(item.price)])));
    setLogs(nextLogs);
    setSummary(nextSummary);
  };

  useEffect(() => {
    loadAdmin().catch(err => setError(err.message));
  }, [rows]);

  useEffect(() => {
    if (tab !== 'Simulation') return;
    api.simulate({ plan, price: Math.max(0, +scenario || 0), count: Math.max(0, +count || 0) })
      .then(setSimulation)
      .catch(err => setError(err.message));
  }, [tab, plan, scenario, count, prices]);

  const selected = invoices.find(item => item.id === +invoiceId);
  const upcoming = rows.filter(r => r.status !== 'Churned' && r.end >= today() && r.end <= new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10));
  const fill = ['Abonnés', 'Paiements', 'Rappels', 'Journal et sauvegarde'].includes(tab);

  const addInvoice = async e => {
    e.preventDefault();
    try {
      await api.createInvoice({ subscriber: +id, total: +amount, due });
      setAmount('');
      setError('');
      await loadAdmin();
      notify('Échéance créée');
    } catch (err) {
      setError(err.message || 'Vérifiez les champs.');
    }
  };

  const pay = async (e, invoice) => {
    e.preventDefault();
    try {
      await api.createPayment({ invoice: invoice.id, amount: Number(amount), method });
      setAmount('');
      setInvoiceId('');
      setError('');
      await refresh();
      await loadAdmin();
      notify('Paiement enregistré');
    } catch (err) {
      setError(err.message || 'Montant invalide ou supérieur au solde.');
    }
  };

  const savePrice = async e => {
    e.preventDefault();
    try {
      await api.updatePlan(plan, +price);
      setPrice('');
      await refresh();
      await loadAdmin();
      notify('Tarif de référence enregistré');
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section className={fill ? 'page-fill' : undefined}>
      <div className="head"><div><h1>Administration</h1><p>Gérez les opérations de votre espace de formation.</p></div></div>
      <div className="actions admin-tabs">
        {['Vue générale', 'Abonnés', 'Paiements', 'Formules', 'Rappels', 'Simulation', 'Journal et sauvegarde'].map(item => (
          <button key={item} className={item === tab ? 'primary' : ''} onClick={() => { setTab(item); setError(''); setAmount(''); setId(''); setInvoiceId(''); }}>{item}</button>
        ))}
      </div>
      {error && <p role="alert" className="admin-error">{error}</p>}

      {tab === 'Vue générale' && <>
        <div className="stats">
          {[['Recettes enregistrées', money(summary.received)], ['Solde à recevoir', money(summary.balance_due)], ['Expirations sous 7 jours', summary.expiring_7_days], ['Abonnés', summary.subscribers || rows.length]].map(([label, value]) => (
            <div className="card stat" key={label}><p>{label}</p><strong>{value}</strong></div>
          ))}
        </div>
        <div className="card">
          <h2>Actions rapides</h2>
          <div className="actions">
            <button className="primary" onClick={() => modal({ type: 'add' })}>+ Ajouter un abonné</button>
            <button onClick={() => setTab('Paiements')}>Gérer les paiements</button>
            <button onClick={() => go('/analytics')}>Voir les analyses</button>
          </div>
        </div>
      </>}

      {tab === 'Abonnés' && (
        <div className="card list-card">
          <div className="list-toolbar">
            <input placeholder="Rechercher un abonné" value={q} onChange={e => setQ(e.target.value)} />
            <div className="actions">
              <button className="primary" onClick={() => modal({ type: 'add' })}>Ajouter</button>
              <button onClick={() => api.downloadCsv().catch(() => exportCSV(rows))}>Exporter CSV</button>
            </div>
          </div>
          <div className="scroll-list tablewrap">
            <table className="data-table">
              <thead><tr><th>Client</th><th>Formule</th><th>Statut</th><th className="col-actions">Actions</th></tr></thead>
              <tbody>
                {rows.filter(r => r.name.toLowerCase().includes(q.toLowerCase())).length
                  ? rows.filter(r => r.name.toLowerCase().includes(q.toLowerCase())).map(r => (
                    <tr key={r.id}>
                      <td>{person(r.name)}</td>
                      <td>{r.plan}</td>
                      <td>{badge(r.status)}</td>
                      <td className="col-actions"><div className="row-actions"><button onClick={() => go('/subscribers/' + r.id)}>Fiche</button><button onClick={() => modal({ type: 'manage', id: r.id })}>Gérer</button></div></td>
                    </tr>
                  ))
                  : <tr><td colSpan="4" className="list-empty">Aucun abonné trouvé.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'Paiements' && <>
        <div className="card">
          <h2>Créer une échéance</h2>
          <form className="admin-form" onSubmit={addInvoice}>
            <label>Abonné<select required value={id} onChange={e => setId(e.target.value)}><option value="">Choisir</option>{rows.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
            <label>Montant dû (DH)<input required type="number" min="0.01" step=".01" value={amount} onChange={e => setAmount(e.target.value)} /></label>
            <label>Date limite<input required type="date" value={due} onChange={e => setDue(e.target.value)} /></label>
            <button className="primary">Créer</button>
          </form>
        </div>
        <div className="card list-card">
          <div className="list-toolbar"><h2>Échéances et règlements</h2></div>
          {!invoices.length && <p style={{ padding: '16px 18px' }}>Aucune échéance. Créez-en une ci-dessus.</p>}
          <div className="scroll-list tablewrap">
            <table className="data-table">
              <thead><tr><th>Abonné</th><th>Montant</th><th>Reste</th><th>Statut</th><th className="col-actions">Actions</th></tr></thead>
              <tbody>
                {invoices.map(invoice => (
                  <tr key={invoice.id}>
                    <td>{person(invoice.subscriber_name || rows.find(r => r.id === invoice.subscriber)?.name)}</td>
                    <td>{money(invoice.total)}</td>
                    <td>{money(invoice.balance)}</td>
                    <td><span className={'badge ' + (invoice.status === 'Payé' ? 'paid' : invoice.status === 'En retard' ? 'late' : 'due')}>{invoice.status}</span></td>
                    <td className="col-actions"><div className="row-actions">{Number(invoice.balance) > 0 && <button onClick={() => { setInvoiceId(String(invoice.id)); setAmount(String(invoice.balance)); setError(''); }}>Encaisser</button>}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected && Number(selected.balance) > 0 && (
            <form className="admin-form" style={{ padding: '0 18px 18px' }} onSubmit={e => pay(e, selected)}>
              <label>Montant reçu<input type="number" required min=".01" step=".01" value={amount} onChange={e => setAmount(e.target.value)} /></label>
              <label>Mode<select value={method} onChange={e => setMethod(e.target.value)}>{['Espèces', 'Carte', 'Virement', 'Autre'].map(item => <option key={item}>{item}</option>)}</select></label>
              <button className="primary">Valider le paiement</button>
              <button type="button" onClick={() => setInvoiceId('')}>Annuler</button>
            </form>
          )}
        </div>
        <div className="card list-card">
          <div className="list-toolbar"><h2>Historique des encaissements</h2></div>
          <div className="scroll-list tablewrap">
            <table className="data-table">
              <thead><tr><th>Date</th><th>Abonné</th><th>Montant</th><th>Mode</th></tr></thead>
              <tbody>
                {payments.length
                  ? payments.map(payment => <tr key={payment.id}><td className="muted">{payment.date}</td><td>{person(payment.subscriber_name)}</td><td>{money(payment.amount)}</td><td>{payment.method}</td></tr>)
                  : <tr><td colSpan="4" className="list-empty">Aucun encaissement enregistré.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </>}

      {tab === 'Formules' && (
        <div className="card list-card">
          <div className="list-toolbar"><div><h2>Tarifs de référence</h2><p>Les nouveaux tarifs sont utilisés pour les simulations ; les échéances existantes restent inchangées.</p></div></div>
          <div className="tablewrap">
            <table className="data-table">
              <thead><tr><th>Formule</th><th>Tarif</th><th className="col-actions">Actions</th></tr></thead>
              <tbody>{plans.map(item => <tr key={item}><td><b>{item}</b></td><td>{money(prices[item] ?? planDetails[item]?.price)} / mois</td><td className="col-actions"><div className="row-actions"><button onClick={() => { setPlan(item); setPrice(String(prices[item] ?? planDetails[item]?.price ?? '')); }}>Modifier</button></div></td></tr>)}</tbody>
            </table>
          </div>
          <form className="admin-form" style={{ padding: '0 18px 18px' }} onSubmit={savePrice}>
            <label>Formule<select value={plan} onChange={e => { setPlan(e.target.value); setPrice(''); }}>{plans.map(item => <option key={item}>{item}</option>)}</select></label>
            <label>Nouveau tarif<input required type="number" min=".01" step=".01" value={price} onChange={e => setPrice(e.target.value)} /></label>
            <button className="primary">Enregistrer</button>
          </form>
        </div>
      )}

      {tab === 'Rappels' && (
        <div className="card list-card">
          <div className="list-toolbar"><div><h2>Expirations dans les 7 jours</h2><p>Préparez un message dans le centre de discussion ; aucun envoi automatique.</p></div></div>
          {!upcoming.length && <p style={{ padding: '16px 18px' }}>Aucune expiration proche.</p>}
          <div className="scroll-list tablewrap">
            <table className="data-table">
              <thead><tr><th>Client</th><th>Expiration</th><th className="col-actions">Actions</th></tr></thead>
              <tbody>{upcoming.map(r => <tr key={r.id}><td>{person(r.name)}</td><td>{r.end}</td><td className="col-actions"><div className="row-actions"><button onClick={() => go('/whatsapp')}>Ouvrir les conversations</button></div></td></tr>)}</tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'Simulation' && (
        <div className="card">
          <h2>Simuler un tarif mensuel</h2>
          <div className="admin-form">
            <label>Formule<select value={plan} onChange={e => setPlan(e.target.value)}>{plans.map(item => <option key={item}>{item}</option>)}</select></label>
            <label>Tarif simulé (DH)<input type="number" min="0" value={scenario} onChange={e => setScenario(e.target.value)} /></label>
            <label>Nombre de clients<input type="number" min="0" step="1" value={count} onChange={e => setCount(e.target.value)} /></label>
          </div>
          <p>Revenu mensuel théorique : <b>{money(simulation?.monthly_revenue ?? 0)}</b></p>
          <p>Écart par rapport au tarif de référence : {money(simulation?.gap ?? 0)}</p>
          <p>Simulation uniquement : aucune donnée réelle modifiée.</p>
        </div>
      )}

      {tab === 'Journal et sauvegarde' && <>
        <div className="card">
          <h2>Sauvegarde locale</h2>
          <button className="primary" onClick={() => api.downloadBackup().catch(err => setError(err.message))}>Exporter la sauvegarde</button>
          <p>Les données sont enregistrées dans PostgreSQL via l'API FastAPI.</p>
        </div>
        <div className="card list-card">
          <div className="list-toolbar"><h2>Historique des opérations</h2></div>
          <div className="scroll-list tablewrap">
            <table className="data-table">
              <thead><tr><th>Date</th><th>Client</th><th>Événement</th></tr></thead>
              <tbody>
                {logs.length
                  ? logs.map((item, index) => <tr key={index}><td className="muted">{item.date}</td><td>{person(item.name)}</td><td>{item.event}</td></tr>)
                  : <tr><td colSpan="3" className="list-empty">Aucun événement enregistré.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </>}
    </section>
  );
}
