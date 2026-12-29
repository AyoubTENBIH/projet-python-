const express = require('express');
const WhatsAppService = require('../services/whatsapp.service');

const router = express.Router();
const whatsapp = new WhatsAppService();

router.post('/initialize', (_req, res) => res.json(whatsapp.initialize()));

router.get('/status', (_req, res) => res.json(whatsapp.getStatus()));

router.post('/messages', async (req, res) => {
  const { chatId, limit } = req.body || {};
  if (!chatId) return res.status(400).json({ error: 'chatId requis' });
  try {
    res.json(await whatsapp.recentMessages(chatId, limit));
  } catch (error) {
    console.error('Erreur lecture messages:', error.message);
    res.status(500).json({ error: error.message });
  }
});

router.post('/send', async (req, res) => {
  const { chatId, message } = req.body || {};
  if (!chatId || !message) return res.status(400).json({ error: 'chatId et message requis' });
  try {
    res.json(await whatsapp.sendMessage(chatId, message));
  } catch (error) {
    console.error('Erreur envoi message:', error.message);
    res.status(500).json({ error: error.message });
  }
});

router.delete('/disconnect', async (_req, res) => res.json(await whatsapp.disconnect()));
router.delete('/logout', async (_req, res) => res.json(await whatsapp.logout()));

// Reprend automatiquement la session WhatsApp déjà enregistrée.
if (whatsapp.hasSavedSession()) whatsapp.initialize();

// whatsapp-web.js peut rejeter une promesse interne pendant le chargement.
// Ne pas fermer la session : le QR code doit rester disponible jusqu'au scan.
process.on('unhandledRejection', (reason) => {
  console.error('Erreur WhatsApp non interceptée:', reason?.message || reason);
});

module.exports = router;
