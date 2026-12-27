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
  sendMessage: (id, text) => request('/api/subscribers/' + id + '/messages', { method: 'POST', body: JSON.stringify({ text, sender: 'admin' }) }),
  ask: question => request('/api/ai/ask', { method: 'POST', body: JSON.stringify({ question }) }),
  journal: () => request('/api/journal'),
  reminders: () => request('/api/reminders'),
  simulate: body => request('/api/admin/simulate', { method: 'POST', body: JSON.stringify(body) }),
  backup: () => request('/api/reports/backup'),
  async downloadCsv() {
    const response = await fetch(API + '/api/reports/subscribers.csv');
    if (!response.ok) throw new Error('Export CSV impossible');
    download('sublytic.csv', await response.blob());
  },
  async downloadBackup() {
    const data = await request('/api/reports/backup');
    download('sublytic-sauvegarde.json', new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  },
};
