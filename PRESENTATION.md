# SmartAbo — Smart Subscriptions

SmartAbo est une plateforme de gestion des abonnements pour une formation en ligne. Elle aide l’administrateur à suivre les apprenants, leurs formules, leurs paiements et leurs échanges WhatsApp, avec l’aide d’un assistant intelligent.

Ce document présente **ce que fait le système**. Il est rédigé pour une présentation devant le professeur.

## Le besoin

Une formation en ligne propose plusieurs formules mensuelles. Sans outil, il devient difficile de savoir :

- qui est encore abonné ;
- qui arrive bientôt à expiration ;
- qui a résilié ;
- qui a encore un reste à payer ;
- comment répondre rapidement aux messages des apprenants.

SmartAbo regroupe ces informations dans un seul espace d’administration.

## Les formules

Trois formules mensuelles sont proposées :

| Formule | Prix | Contenu |
|---|---|---|
| Basic | 49 DH / mois | Accès aux cours de base |
| Standard | 99 DH / mois | Tous les cours et les exercices |
| Premium | 199 DH / mois | Cours, exercices et accompagnement personnalisé |

Les tarifs peuvent être ajustés dans l’administration. Une simulation permet aussi de voir l’effet d’un nouveau prix avant de l’appliquer.

## Vue d’ensemble

La page d’accueil donne une lecture rapide de l’activité :

- nombre d’abonnés, d’abonnements actifs et de résiliations ;
- taux de rétention ;
- répartition entre Basic, Standard et Premium ;
- évolution des nouveaux abonnements, des départs et des réactivations ;
- liste des abonnements qui expirent bientôt.

Les pages **Analytics** et **Cohorts** permettent d’aller plus loin : performance des abonnements, et suivi de la rétention selon le mois d’inscription.

## Abonnés et abonnements

L’administrateur peut :

- consulter la liste des abonnés ;
- rechercher un client, filtrer par formule ou par statut ;
- ajouter un abonné ;
- ouvrir sa fiche : identité, formule, dates, statut, historique et messages WhatsApp ;
- changer de formule, renouveler ou résilier un abonnement.

Les statuts utilisés sont : actif, expire bientôt, résilié et réactivé.

## Administration

La partie Administration sert aux opérations du quotidien :

- voir les recettes enregistrées, le solde encore dû et les expirations proches ;
- créer une échéance de paiement ;
- enregistrer un règlement, total ou partiel ;
- suivre l’historique des encaissements ;
- modifier les tarifs de référence ;
- préparer le suivi des abonnements qui expirent dans les 7 jours ;
- simuler un changement de tarif ;
- consulter le journal des opérations et télécharger une sauvegarde.

## WhatsApp

Le centre WhatsApp permet de parler aux contacts depuis l’application.

Pour la connexion réelle, le projet utilise la bibliothèque **whatsapp-web.js** avec **Node.js**. L’administrateur scanne un QR code, comme pour WhatsApp Web, et le numéro reste lié tant que la session n’est pas déliée.

Fonctions principales :

- **Connexion** : lier le WhatsApp de la formation.
- **Déconnexion** : couper la session en cours, sans perdre les contacts enregistrés.
- **Logout** : délier le compte, pour pouvoir scanner un autre numéro.
- **Contacts** : ajouter une personne, ou importer une liste CSV / Excel.
- **Conversations** : lire les échanges et répondre.
- **Campagnes** : envoyer un même message à plusieurs contacts.

Une campagne peut utiliser un modèle et des informations du client, par exemple son prénom, sa formule ou sa date d’expiration. On peut l’enregistrer en brouillon, la lancer, la mettre en pause, la reprendre ou l’annuler. Le suivi indique les messages envoyés, livrés, lus ou en échec.

Deux modes existent :

- **mode démo** : le message est enregistré dans l’application, sans partir réellement ;
- **envoi réel** : le message part vers le numéro du contact.

Si un abonné répond **STOP**, il n’est plus inclus dans les campagnes suivantes.

## Intelligence artificielle

L’assistant utilise l’**API Gemini**. Il ne répond pas au hasard : il s’appuie sur les données de SmartAbo, c’est-à-dire les abonnés, les formules, les dates, les paiements et les derniers messages.

### Réponses WhatsApp

Quand un abonné écrit sur WhatsApp, l’IA peut envoyer une première réponse. Elle s’appuie sur :

- la fiche de l’abonné ;
- sa formule et son prix ;
- l’intention du message, par exemple une question, un paiement ou une résiliation ;
- les derniers échanges.

Règles importantes :

- la réponse automatique concerne seulement un numéro déjà enregistré comme abonné ;
- un contact personnel, non lié à un abonnement, ne reçoit pas de réponse automatique ;
- après cette première réponse, un conseiller reprend la conversation ;
- l’IA ne invente ni paiement, ni réduction, ni date.

L’administrateur peut aussi demander une proposition de réponse, puis l’envoyer lui-même.

### Assistant de gestion

La page **AI Assistant** est un chat avec l’administrateur. On peut lui demander, par exemple :

- la rétention actuelle ;
- les abonnés qui risquent de résilier ;
- le prix ou la date d’expiration d’un apprenant.

L’assistant lit les données au moment de la question, puis répond en français. On peut enchaîner plusieurs questions, comme dans une conversation.

## Rapports et alertes

- export de la liste des abonnés en CSV, ouvrable dans Excel ;
- liste des abonnements qui expirent bientôt ;
- cloche de notifications pour les échéances proches.

## Settings

La page Settings regroupe les réglages utiles à la démonstration :

- connexion, déconnexion et logout WhatsApp ;
- jeton de l’API Gemini ;
- fournisseur et modèle de l’IA ;
- consignes données à l’assistant ;
- activation de la réponse automatique.

Le jeton déjà enregistré n’est pas réaffiché. On peut le remplacer en en collant un nouveau.

## Parcours conseillé pour la présentation

1. Ouvrir la vue d’ensemble et montrer les chiffres, les formules et les expirations.
2. Ouvrir un abonné, puis changer ou renouveler son abonnement.
3. Montrer un paiement et le reste à recevoir dans Administration.
4. Vérifier dans Settings que WhatsApp et l’IA sont prêts.
5. Envoyer une campagne en mode démo, ou montrer une conversation déjà enregistrée.
6. Montrer qu’une réponse automatique ne part que vers un abonné, puis qu’un conseiller reprend la main.
7. Poser une question à AI Assistant, par exemple sur une formule ou une date d’expiration.
8. Exporter le fichier des abonnés.

## Ce que le projet apporte

SmartAbo ne se limite pas à une liste d’abonnés. Il relie la gestion des formules, le suivi des paiements, la communication WhatsApp et l’aide de l’IA. L’administrateur voit la situation, contacte les apprenants, et garde la décision finale après la première réponse automatique.
