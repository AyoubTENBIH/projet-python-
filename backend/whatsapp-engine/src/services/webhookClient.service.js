/**
 * Envoie les événements WhatsApp vers l'API FastAPI.
 */
class WebhookClientService {
  constructor() {
    this.apiUrl = process.env.API_URL || 'http://127.0.0.1:8000';
    this.webhookPath = '/api/whatsapp/webhook';
    this.token = process.env.ENGINE_TOKEN || 'sublytic-whatsapp';
    this.timeout = 15000;
  }

  async sendWebhook(event, data) {
    try {
      const response = await fetch(`${this.apiUrl}${this.webhookPath}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Engine-Token': this.token },
        body: JSON.stringify({ event, data }),
        signal: AbortSignal.timeout(this.timeout),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch (error) {
      console.error(`[WebhookClient] Erreur envoi webhook ${event}:`, error.message);
      return { success: false, error: error.message };
    }
  }

  notifyMessageReceived(messageId, from, phone, content, type = 'text', name = '') {
    return this.sendWebhook('message-received', {
      messageId, from, phone, content, type, name, timestamp: new Date().toISOString(),
    });
  }

  notifyMessageSent(messageId, to, phone, content) {
    return this.sendWebhook('message-sent', {
      messageId, to, phone, content, timestamp: new Date().toISOString(),
    });
  }

  notifyMessageDelivered(messageId) {
    return this.sendWebhook('message-delivered', { messageId, timestamp: new Date().toISOString() });
  }

  notifyMessageRead(messageId) {
    return this.sendWebhook('message-read', { messageId, timestamp: new Date().toISOString() });
  }
}

module.exports = new WebhookClientService();
