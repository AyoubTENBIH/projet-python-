require('dotenv').config({ path: require('path').join(__dirname, '.env') });
const express = require('express');

const app = express();
const token = process.env.ENGINE_TOKEN || 'sublytic-whatsapp';

app.use(express.json());

app.get('/health', (_req, res) => res.json({ service: 'whatsapp-engine', status: 'ok' }));

// Seule l'API FastAPI doit appeler le moteur.
app.use('/whatsapp', (req, res, next) => {
  if (req.get('X-Engine-Token') !== token) return res.status(401).json({ error: 'Jeton invalide' });
  next();
}, require('./src/routes/whatsapp.routes'));

const PORT = process.env.PORT || 3002;
app.listen(PORT, '127.0.0.1', () => {
  console.log(`WhatsApp Engine démarré : http://127.0.0.1:${PORT}`);
});
