const API = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const response = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    let message = 'Erreur API';
    try {
      const data = await response.json();
      if (typeof data.detail === 'string') message = data.detail;
    } catch {
      /* ignore */
    }
    throw new Error(message);
  }
  const type = response.headers.get('content-type') || '';
  if (type.includes('application/json')) return response.json();
  return response.text();
}

function download(filename, blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const api = {
  health: () => request('/api/health'),
  subscribers: () => request('/api/subscribers'),
  subscriber: id => request('/api/subscribers/' + id),
  createSubscriber: body => request('/api/subscribers', { method: 'POST', body: JSON.stringify(body) }),
  manageSubscriber: (id, body) => request('/api/subscribers/' + id + '/manage', { method: 'POST', body: JSON.stringify(body) }),
  plans: () => request('/api/plans'),
  updatePlan: (name, price) => request('/api/plans/' + name, { method: 'PUT', body: JSON.stringify({ price }) }),
  invoices: () => request('/api/invoices'),
  createInvoice: body => request('/api/invoices', { method: 'POST', body: JSON.stringify(body) }),
  payments: () => request('/api/payments'),
  createPayment: body => request('/api/payments', { method: 'POST', body: JSON.stringify(body) }),
  overview: period => request('/api/analytics/overview?period=' + period),
  cohorts: month => request('/api/analytics/cohorts?month=' + encodeURIComponent(month)),
  summary: () => request('/api/analytics/summary'),
  conversations: () => request('/api/conversations'),
  messages: id => request('/api/subscribers/' + id + '/messages'),
  sendMessage: (id, text, live = false, sender = 'admin') => request('/api/subscribers/' + id + '/messages', { method: 'POST', body: JSON.stringify({ text, sender, live }) }),
  whatsappStatus: () => request('/api/whatsapp/status'),
  whatsappConnect: () => request('/api/whatsapp/connect', { method: 'POST' }),
  whatsappDisconnect: () => request('/api/whatsapp/disconnect', { method: 'POST' }),
  whatsappLogout: () => request('/api/whatsapp/logout', { method: 'POST' }),
  contacts: () => request('/api/whatsapp/contacts'),
  createContact: body => request('/api/whatsapp/contacts', { method: 'POST', body: JSON.stringify(body) }),
  importSubscribers: () => request('/api/whatsapp/contacts/subscribers', { method: 'POST' }),
  async importContacts(file) {
    const body = new FormData();
    body.append('file', file);
    const response = await fetch(API + '/api/whatsapp/contacts/import', { method: 'POST', body });
    if (!response.ok) {
      let message = 'Import impossible';
      try {
        const data = await response.json();
        if (typeof data.detail === 'string') message = data.detail;
      } catch { /* ignore */ }
      throw new Error(message);
    }
    return response.json();
  },
  contactMessages: id => request('/api/whatsapp/contacts/' + id + '/messages'),
  sendContactMessage: (id, text) => request('/api/whatsapp/contacts/' + id + '/messages', { method: 'POST', body: JSON.stringify({ text }) }),
  updateContact: (id, body) => request('/api/whatsapp/contacts/' + id, { method: 'PUT', body: JSON.stringify(body) }),
  contactAiReply: id => request('/api/whatsapp/contacts/' + id + '/ai-reply', { method: 'POST' }),
  context: id => request('/api/subscribers/' + id + '/context'),
  updateContext: (id, body) => request('/api/subscribers/' + id + '/context', { method: 'PUT', body: JSON.stringify(body) }),
  aiReply: id => request('/api/subscribers/' + id + '/ai-reply', { method: 'POST' }),
  templates: () => request('/api/templates'),
  createTemplate: body => request('/api/templates', { method: 'POST', body: JSON.stringify(body) }),
  campaigns: () => request('/api/campaigns'),
  campaign: id => request('/api/campaigns/' + id),
  createCampaign: body => request('/api/campaigns', { method: 'POST', body: JSON.stringify(body) }),
  launchCampaign: (id, live) => request('/api/campaigns/' + id + '/launch', { method: 'POST', body: JSON.stringify({ live }) }),
  campaignAction: (id, action) => request('/api/campaigns/' + id + '/' + action, { method: 'POST' }),
  deleteCampaign: id => request('/api/campaigns/' + id, { method: 'DELETE' }),
  aiSettings: () => request('/api/ai/settings'),
  updateAiSettings: body => request('/api/ai/settings', { method: 'PUT', body: JSON.stringify(body) }),
  ask: (question, history = []) => request('/api/ai/ask', { method: 'POST', body: JSON.stringify({ question, history }) }),
  journal: () => request('/api/journal'),
  reminders: () => request('/api/reminders'),
  simulate: body => request('/api/admin/simulate', { method: 'POST', body: JSON.stringify(body) }),
  backup: () => request('/api/reports/backup'),
  async downloadCsv() {
    const response = await fetch(API + '/api/reports/subscribers.csv');
    if (!response.ok) throw new Error('Export CSV impossible');
    download('smartabo.csv', await response.blob());
  },
  async downloadBackup() {
    const data = await request('/api/reports/backup');
    download('smartabo-sauvegarde.json', new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  },
};
