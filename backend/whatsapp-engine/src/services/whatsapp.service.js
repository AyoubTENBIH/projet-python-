const { Client, LocalAuth } = require('whatsapp-web.js');
const qrcode = require('qrcode');
const path = require('path');
const fs = require('fs');
const { execFile } = require('child_process');
const { promisify } = require('util');
const webhookClient = require('./webhookClient.service.js');

const execFileAsync = promisify(execFile);

/**
 * Une seule session WhatsApp pour la plateforme Sublytic.
 */
class WhatsAppService {
  constructor() {
    this.client = null;
    this.isReady = false;
    this.initializing = false;
    this.connectedAt = null;
    this.phoneNumber = null;
    this.qrImage = null;
    this.loading = false;
    this.error = null;
    this.recovering = false;
    this.launchTries = 0;
    this.watch = null;
    this.sessionPath = path.join(__dirname, '..', '..', 'sessions');
    if (!fs.existsSync(this.sessionPath)) {
      fs.mkdirSync(this.sessionPath, { recursive: true });
    }
    this.watch = setInterval(() => {
      this.checkAlive().catch((error) => console.error('Contrôle WhatsApp:', error?.message || error));
    }, 20000);
  }

  _digitsOnly(value) {
    return String(value || '').replace(/[^\d]/g, '');
  }

  _markReady() {
    this.isReady = true;
    this.qrImage = null;
    this.loading = false;
    this.error = null;
    this.connectedAt = new Date().toISOString();
    const wid = this.client?.info?.wid;
    const rawUser = wid?.user || wid?._serialized?.split('@')?.[0] || null;
    this.phoneNumber = rawUser ? `+${this._digitsOnly(rawUser)}` : null;
    try { fs.writeFileSync(path.join(this.sessionPath, 'linked'), this.phoneNumber || '1'); } catch {}
  }

  _reset() {
    this.client = null;
    this.isReady = false;
    this.qrImage = null;
    this.loading = false;
    this.connectedAt = null;
    this.phoneNumber = null;
  }

  _sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async _close(client) {
    if (!client) return;
    client.removeAllListeners();
    const browser = client.pupBrowser;
    try { await client.destroy(); } catch {}
    try {
      const proc = browser?.process?.();
      if (proc && proc.exitCode === null) proc.kill();
    } catch {}
  }

  async _sessionBrowserPids() {
    if (process.platform !== 'win32') return [];
    const script = [
      "$needle = @'",
      this.sessionPath,
      "'@",
      "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" |",
      'Where-Object { $_.CommandLine -and $_.CommandLine.Contains($needle) } |',
      'Select-Object -ExpandProperty ProcessId',
    ].join('\n');
    try {
      const { stdout } = await execFileAsync('powershell.exe', ['-NoProfile', '-Command', script], { windowsHide: true });
      return stdout.split(/\s+/).map(Number).filter((pid) => pid > 0);
    } catch {
      return [];
    }
  }

  async _freeProfile() {
    // destroy() ne ferme pas toujours Chrome. Le profil reste alors verrouillé
    // et la reconnexion échoue avec « browser is already running ».
    await this._sleep(800);
    let pids = await this._sessionBrowserPids();
    if (pids.length) {
      await this._sleep(1500);
      pids = await this._sessionBrowserPids();
    }
    if (pids.length) {
      const script = `Stop-Process -Id ${pids.join(',')} -Force -ErrorAction SilentlyContinue`;
      try {
        await execFileAsync('powershell.exe', ['-NoProfile', '-Command', script], { windowsHide: true });
      } catch {}
      await this._sleep(800);
    }
    const left = await this._sessionBrowserPids();
    if (left.length) return;
    const sessionDir = path.join(this.sessionPath, 'session');
    for (const name of ['SingletonLock', 'SingletonCookie', 'SingletonSocket', 'lockfile']) {
      try { fs.rmSync(path.join(sessionDir, name), { force: true }); } catch {}
    }
  }

  async fail(reason) {
    const client = this.client;
    this._reset();
    this.initializing = false;
    this.error = reason === 'auth timeout'
      ? 'WhatsApp Web ne répond pas. Vérifiez la connexion internet puis réessayez.'
      : reason?.message || String(reason);
    await this._close(client);
    await this._freeProfile();
  }

  initialize() {
    if (this.client || this.initializing || this.recovering) return this.getStatus();

    this.initializing = true;
    this.error = null;
    this._launch().catch(async (error) => {
      console.error('Erreur initialisation WhatsApp:', error?.message || error);
      await this.fail(error);
    });
    return this.getStatus();
  }

  async _launch() {
    await this._freeProfile();
    if (!this.initializing || this.client) return;
    // Le user-agent par défaut de whatsapp-web.js (Chrome 101 / macOS) ne correspond
    // plus au navigateur réellement lancé, et WhatsApp Web délie alors la session.
    const client = new Client({
      authStrategy: new LocalAuth({ dataPath: this.sessionPath }),
      authTimeoutMs: 300000,
      qrMaxRetries: 0,
      userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.7680.31 Safari/537.36',
      webVersion: '2.3000.1060959748-alpha',
      webVersionCache: {
        type: 'remote',
        remotePath: 'https://raw.githubusercontent.com/wppconnect-team/wa-version/main/html/{version}.html',
      },
      puppeteer: {
        headless: true,
        protocolTimeout: 300000,
        args: [
          '--no-sandbox',
          '--disable-setuid-sandbox',
          '--disable-dev-shm-usage',
          '--disable-accelerated-2d-canvas',
          '--no-first-run',
          '--no-zygote',
          '--disable-gpu',
          '--disable-background-timer-throttling',
          '--disable-backgrounding-occluded-windows',
          '--disable-renderer-backgrounding',
        ],
      },
    });

    this.client = client;
    this.setupEventHandlers();
    try {
      await client.initialize();
      if (this.client === client) {
        this.initializing = false;
        this.launchTries = 0;
      } else {
        await this._close(client);
      }
    } catch (error) {
      if (this.client !== client) {
        await this._close(client);
        return;
      }
      const locked = /already running/i.test(String(error?.message || error));
      console.error('Erreur initialisation WhatsApp:', error?.message || error);
      await this.fail(error);
      if (locked && this.launchTries < 2 && this.hasSavedSession()) {
        this.launchTries += 1;
        console.error('Nouvelle tentative WhatsApp après libération du navigateur');
        this.initialize();
      }
    }
  }

  setupEventHandlers() {
    this.client.on('qr', async (qr) => {
      if (this.loading) return;
      this.error = null;
      this.qrImage = await qrcode.toDataURL(qr);
      console.log('QR WhatsApp prêt');
    });

    this.client.on('loading_screen', () => {
      this.loading = true;
      this.qrImage = null;
    });

    this.client.on('ready', () => {
      console.log('Client WhatsApp prêt');
      this._markReady();
      this.client?.pupBrowser?.once('disconnected', () => {
        this.recover('navigateur WhatsApp fermé').catch((error) => console.error(error?.message || error));
      });
    });

    this.client.on('authenticated', () => {
      console.log('WhatsApp authentifié');
      this.loading = true;
      this.qrImage = null;
      setTimeout(() => {
        if (!this.isReady && this.client?.info?.wid) this._markReady();
      }, 4000);
    });

    this.client.on('auth_failure', (msg) => {
      console.error('Échec auth WhatsApp:', msg);
      this.error = String(msg);
    });

    this.client.on('disconnected', (reason) => {
      console.log('WhatsApp déconnecté:', reason);
      try { fs.rmSync(path.join(this.sessionPath, 'linked'), { force: true }); } catch {}
      this.isReady = false;
      this.loading = false;
      this.qrImage = null;
      this.connectedAt = null;
      this.phoneNumber = null;
      // Après un LOGOUT, la bibliothèque recharge WhatsApp Web et renvoie un QR.
      // Fermer le navigateur ici coupe cette reprise et provoque « detached Frame ».
      if (reason === 'LOGOUT' && this.client) {
        this.error = 'WhatsApp a interrompu la liaison. Scannez le nouveau QR code.';
        return;
      }
      const client = this.client;
      this._reset();
      this.initializing = false;
      this._close(client);
    });

    this.client.on('message', async (msg) => {
      try {
        if (msg.fromMe || msg.isStatus || msg.from.endsWith('@g.us')) return;
        const content = msg.body || '';
        if (!content) return;

        if (!/@(c\.us|lid)$/.test(msg.from)) return;
        const contact = await msg.getContact().catch(() => null);
        const phone = await this._phoneOf(msg.from, contact);
        const name = contact?.name || contact?.pushname || msg._data?.notifyName || '';
        console.log('Message WhatsApp reçu de', phone || msg.from);

        await webhookClient.notifyMessageReceived(
          msg.id._serialized,
          msg.from,
          phone,
          content,
          msg.hasMedia ? msg.type : 'text',
          name,
        );
      } catch (error) {
        console.error('[WhatsAppService] Erreur traitement message reçu:', error);
      }
    });

    // Les messages envoyés depuis le téléphone complètent le contexte.
    this.client.on('message_create', async (msg) => {
      try {
        if (!msg.fromMe || msg.isStatus) return;
        const chatId = msg.to || '';
        if (!/@(c\.us|lid)$/.test(chatId)) return;
        const content = msg.body || '';
        if (!content) return;
        const phone = await this._phoneOf(chatId, null);
        await webhookClient.notifyMessageSent(msg.id._serialized, chatId, phone, content);
      } catch (error) {
        console.error('[WhatsAppService] Erreur traitement message envoyé:', error);
      }
    });

    // whatsapp-web.js MessageAck : 2 livré, 3 lu, 4 écouté
    this.client.on('message_ack', async (msg, ack) => {
      if (!msg?.id?._serialized || !msg.fromMe) return;
      const ackNum = Number(ack);
      if (ackNum >= 3) await webhookClient.notifyMessageRead(msg.id._serialized);
      else if (ackNum >= 2) await webhookClient.notifyMessageDelivered(msg.id._serialized);
    });
  }

  _ensureReady() {
    if (!this.isReady || !this.client) throw new Error('Client WhatsApp non prêt');
  }

  _pageLost(error) {
    return /detached Frame|Target closed|Session closed|Protocol error/i.test(String(error?.message || error || ''));
  }

  async pageAlive() {
    const page = this.client?.pupPage;
    if (!this.isReady || !page || page.isClosed()) return false;
    try {
      await page.evaluate(() => true);
      return true;
    } catch {
      return false;
    }
  }

  async checkAlive() {
    if (this.recovering || this.initializing) return;
    if (!this.isReady) {
      if (this.hasSavedSession() && /already running/i.test(this.error || '')) {
        await this.recover('profil navigateur encore ouvert');
      }
      return;
    }
    if (!(await this.pageAlive())) await this.recover('page WhatsApp interrompue');
  }

  async recover(reason) {
    if (this.recovering || !this.hasSavedSession()) return;
    this.recovering = true;
    console.error('Reconnexion WhatsApp:', reason);
    const client = this.client;
    this._reset();
    this.initializing = false;
    this.error = 'La session WhatsApp s’est interrompue. Reconnexion en cours…';
    await this._close(client);
    await this._freeProfile();
    this.recovering = false;
    this.launchTries = 0;
    this.initialize();
  }

  async sendMessage(chatId, message) {
    this._ensureReady();
    if (!(await this.pageAlive())) {
      await this.recover('envoi impossible, page interrompue');
      throw new Error('WhatsApp se reconnecte. Réessayez dans un instant.');
    }
    const raw = String(chatId || '').trim();
    if (!raw) throw new Error('chatId invalide');

    let target = raw;
    if (!raw.endsWith('@lid')) {
      const numberId = await this.client.getNumberId(this._digitsOnly(raw));
      if (!numberId) throw new Error('Ce numéro n\'est pas inscrit sur WhatsApp');
      target = numberId._serialized;
    }

    const chat = await this.client.getChatById(target);
    if (!chat) throw new Error(`Chat introuvable pour ${target}`);
    const result = await chat.sendMessage(message, { sendSeen: false });
    return { success: true, messageId: result?.id?._serialized || null, chatId: target };
  }

  async recentMessages(chatId, limit = 10) {
    this._ensureReady();
    if (!(await this.pageAlive())) {
      await this.recover('lecture impossible, page interrompue');
      throw new Error('WhatsApp se reconnecte. Réessayez dans un instant.');
    }
    const raw = String(chatId || '').trim();
    if (!raw) throw new Error('chatId invalide');
    let target = raw;
    if (!raw.endsWith('@lid')) {
      const numberId = await this.client.getNumberId(this._digitsOnly(raw));
      if (numberId) target = numberId._serialized;
    }
    const chat = await this.client.getChatById(target);
    if (!chat) return { messages: [] };
    const messages = await chat.fetchMessages({ limit: Math.min(Math.max(Number(limit) || 10, 1), 20) });
    return {
      messages: messages
        .filter((item) => item.body)
        .map((item) => ({
          id: item.id?._serialized || null,
          fromMe: !!item.fromMe,
          text: item.body,
          timestamp: item.timestamp || null,
        })),
    };
  }

  async _phoneOf(id, contact) {
    if (id.endsWith('@c.us')) return id.split('@')[0];
    try {
      const [pair] = await this.client.getContactLidAndPhone([id]);
      if (pair?.pn) return pair.pn.split('@')[0];
    } catch {}
    return contact?.number && contact.number !== id.split('@')[0] ? contact.number : '';
  }

  hasSavedSession() {
    return fs.existsSync(path.join(this.sessionPath, 'linked'));
  }

  async logout() {
    const client = this.client;
    if (client && this.isReady) {
      try { await client.logout(); } catch {}
    }
    const status = await this.disconnect();
    try {
      fs.rmSync(path.join(this.sessionPath, 'linked'), { force: true });
      fs.rmSync(path.join(this.sessionPath, 'session'), { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
    } catch {}
    return status;
  }

  async disconnect() {
    const client = this.client;
    this._reset();
    this.initializing = false;
    this.error = null;
    await this._close(client);
    await this._freeProfile();
    return this.getStatus();
  }

  getStatus() {
    let state = 'disconnected';
    if (this.isReady) state = 'ready';
    else if (this.recovering) state = 'connecting';
    else if (this.loading) state = 'authenticated';
    else if (this.qrImage) state = 'qr';
    else if (this.client) state = 'connecting';
    return {
      state,
      isReady: this.isReady,
      connectedAt: this.connectedAt,
      phoneNumber: this.phoneNumber,
      qrImage: this.qrImage,
      error: this.error,
    };
  }
}

module.exports = WhatsAppService;
