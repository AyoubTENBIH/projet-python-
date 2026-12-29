from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import get_ai_settings
from app.models import Conversation, HistoryEvent, Invoice, Message, MessageTemplate, Payment, Plan, Subscriber
from app.whatsapp import remember


PLANS = [
    ("Basic", 49, "Accès aux cours de base"),
    ("Standard", 99, "Tous les cours et exercices"),
    ("Premium", 199, "Cours, exercices et accompagnement personnalisé"),
]

# Jeu de démonstration : 60 apprenants d'une plateforme de formation en ligne au Maroc.
# Les dates sont calées sur décembre 2026 pour que les expirations, cohortes et paiements restent cohérents.
SUBSCRIBERS = [
    {"name": "Yasmine El Amrani", "email": "yasmine.elamrani@gmail.com", "phone": "+212 6 61 24 18 07", "plan": "Premium", "start": date(2026, 7, 3), "end": date(2027, 1, 18), "status": "Active",
     "history": [(date(2026, 7, 3), "First subscription"), (date(2026, 10, 3), "Renew")],
     "messages": [("client", "Bonjour, le module Python avancé est-il inclus dans Premium ?", datetime(2026, 12, 18, 9, 12)),
                  ("admin", "Oui Yasmine, tous les modules et le coaching sont inclus.", datetime(2026, 12, 18, 9, 40))]},
    {"name": "Mehdi Bennani", "email": "mehdi.bennani@outlook.com", "phone": "+212 6 62 11 45 90", "plan": "Standard", "start": date(2026, 7, 11), "end": date(2026, 11, 11), "status": "Churned",
     "history": [(date(2026, 7, 11), "First subscription"), (date(2026, 11, 11), "Cancel Subscription")],
     "messages": [("client", "Je dois arrêter pour le moment, merci pour les cours.", datetime(2026, 11, 10, 18, 5))]},
    {"name": "Salma Idrissi", "email": "salma.idrissi@gmail.com", "phone": "+212 6 70 33 82 14", "plan": "Basic", "start": date(2026, 7, 18), "end": date(2027, 2, 2), "status": "Active",
     "history": [(date(2026, 7, 18), "First subscription")],
     "messages": []},
    {"name": "Omar Tazi", "email": "omar.tazi@gmail.com", "phone": "+212 6 63 08 27 51", "plan": "Standard", "start": date(2026, 7, 22), "end": date(2026, 12, 28), "status": "Active",
     "history": [(date(2026, 7, 22), "First subscription"), (date(2026, 10, 22), "Renew")],
     "messages": [("client", "Mon abonnement se termine bientôt, je peux renouveler en ligne ?", datetime(2026, 12, 24, 14, 20)),
                  ("admin", "Oui Omar, le renouvellement Standard est à 99 DH / mois.", datetime(2026, 12, 24, 15, 2))]},
    {"name": "Imane Chraibi", "email": "imane.chraibi@student.um5.ac.ma", "phone": "+212 6 64 90 13 66", "plan": "Premium", "start": date(2026, 7, 28), "end": date(2027, 1, 28), "status": "Reactivated",
     "history": [(date(2026, 7, 28), "First subscription"), (date(2026, 9, 30), "Cancel Subscription"), (date(2026, 11, 6), "Renew")],
     "messages": [("admin", "Content de vous revoir Imane. Votre accès Premium est rétabli.", datetime(2026, 11, 6, 11, 15))]},
    {"name": "Hamza Alaoui", "email": "hamza.alaoui@gmail.com", "phone": "+212 6 65 41 77 23", "plan": "Basic", "start": date(2026, 8, 2), "end": date(2027, 1, 9), "status": "Active",
     "history": [(date(2026, 8, 2), "First subscription")], "messages": []},
    {"name": "Nour El Fassi", "email": "nour.elfassi@gmail.com", "phone": "+212 6 66 19 54 08", "plan": "Standard", "start": date(2026, 8, 6), "end": date(2027, 2, 6), "status": "Active",
     "history": [(date(2026, 8, 6), "First subscription"), (date(2026, 9, 6), "Change Plan")], "messages": []},
    {"name": "Ayoub Mansouri", "email": "ayoub.mansouri@outlook.com", "phone": "+212 6 67 72 30 41", "plan": "Premium", "start": date(2026, 8, 9), "end": date(2026, 12, 9), "status": "Churned",
     "history": [(date(2026, 8, 9), "First subscription"), (date(2026, 12, 9), "Cancel Subscription")],
     "messages": [("client", "Le rythme est trop soutenu pour moi en ce moment.", datetime(2026, 12, 8, 20, 11))]},
    {"name": "Khadija Berrada", "email": "khadija.berrada@gmail.com", "phone": "+212 6 68 25 61 37", "plan": "Standard", "start": date(2026, 8, 14), "end": date(2026, 12, 30), "status": "Active",
     "history": [(date(2026, 8, 14), "First subscription")],
     "messages": [("client", "Pouvez-vous m'envoyer le reçu du dernier paiement ?", datetime(2026, 12, 21, 10, 4)),
                  ("admin", "Bien sûr Khadija, le paiement de 99 DH a bien été enregistré.", datetime(2026, 12, 21, 10, 28))]},
    {"name": "Reda Amrani", "email": "reda.amrani@gmail.com", "phone": "+212 6 69 84 12 55", "plan": "Basic", "start": date(2026, 8, 19), "end": date(2027, 1, 19), "status": "Active",
     "history": [(date(2026, 8, 19), "First subscription")], "messages": []},
    {"name": "Sofia Benjelloun", "email": "sofia.benjelloun@gmail.com", "phone": "+212 6 71 06 48 29", "plan": "Premium", "start": date(2026, 8, 23), "end": date(2027, 2, 23), "status": "Active",
     "history": [(date(2026, 8, 23), "First subscription"), (date(2026, 11, 23), "Renew")], "messages": []},
    {"name": "Anas Lahlou", "email": "anas.lahlou@student.um5.ac.ma", "phone": "+212 6 72 57 93 16", "plan": "Standard", "start": date(2026, 8, 27), "end": date(2027, 1, 4), "status": "Active",
     "history": [(date(2026, 8, 27), "First subscription")],
     "messages": [("client", "Est-ce que les exercices SQL restent disponibles après l'examen ?", datetime(2026, 12, 22, 16, 45))]},
    {"name": "Maryam Kadiri", "email": "maryam.kadiri@gmail.com", "phone": "+212 6 73 38 20 74", "plan": "Basic", "start": date(2026, 8, 30), "end": date(2026, 10, 30), "status": "Churned",
     "history": [(date(2026, 8, 30), "First subscription"), (date(2026, 10, 30), "Cancel Subscription")], "messages": []},
    {"name": "Ilyas Sqalli", "email": "ilyas.sqalli@gmail.com", "phone": "+212 6 74 15 66 02", "plan": "Standard", "start": date(2026, 9, 2), "end": date(2027, 1, 12), "status": "Active",
     "history": [(date(2026, 9, 2), "First subscription")], "messages": []},
    {"name": "Hiba Ouazzani", "email": "hiba.ouazzani@outlook.com", "phone": "+212 6 75 49 81 33", "plan": "Premium", "start": date(2026, 9, 5), "end": date(2026, 12, 31), "status": "Active",
     "history": [(date(2026, 9, 5), "First subscription")],
     "messages": [("client", "Je souhaite prolonger Premium pour la session de janvier.", datetime(2026, 12, 25, 19, 8)),
                  ("admin", "Parfait Hiba, je vous prépare le renouvellement.", datetime(2026, 12, 25, 19, 31))]},
    {"name": "Zakaria Filali", "email": "zakaria.filali@gmail.com", "phone": "+212 6 76 22 07 58", "plan": "Basic", "start": date(2026, 9, 8), "end": date(2027, 1, 22), "status": "Active",
     "history": [(date(2026, 9, 8), "First subscription")], "messages": []},
    {"name": "Aya Bennis", "email": "aya.bennis@gmail.com", "phone": "+212 6 77 63 44 19", "plan": "Standard", "start": date(2026, 9, 11), "end": date(2027, 2, 11), "status": "Reactivated",
     "history": [(date(2026, 9, 11), "First subscription"), (date(2026, 10, 20), "Cancel Subscription"), (date(2026, 12, 2), "Renew")],
     "messages": [("admin", "Votre accès Standard est de nouveau actif jusqu'au 11 février.", datetime(2026, 12, 2, 12, 10))]},
    {"name": "Amine Cherkaoui", "email": "amine.cherkaoui@gmail.com", "phone": "+212 6 78 90 35 64", "plan": "Premium", "start": date(2026, 9, 14), "end": date(2027, 1, 14), "status": "Active",
     "history": [(date(2026, 9, 14), "First subscription")], "messages": []},
    {"name": "Ghita Naciri", "email": "ghita.naciri@student.um5.ac.ma", "phone": "+212 6 79 18 72 40", "plan": "Basic", "start": date(2026, 9, 17), "end": date(2027, 1, 27), "status": "Active",
     "history": [(date(2026, 9, 17), "First subscription")], "messages": []},
    {"name": "Younes Hajji", "email": "younes.hajji@gmail.com", "phone": "+212 6 80 54 29 11", "plan": "Standard", "start": date(2026, 9, 21), "end": date(2026, 11, 21), "status": "Churned",
     "history": [(date(2026, 9, 21), "First subscription"), (date(2026, 11, 21), "Cancel Subscription")], "messages": []},
    {"name": "Rim El Khattabi", "email": "rim.elkhattabi@gmail.com", "phone": "+212 6 81 37 60 85", "plan": "Premium", "start": date(2026, 9, 24), "end": date(2027, 2, 24), "status": "Active",
     "history": [(date(2026, 9, 24), "First subscription"), (date(2026, 12, 1), "Change Plan")],
     "messages": [("client", "Merci pour le passage en Premium, le coaching m'aide beaucoup.", datetime(2026, 12, 3, 9, 22))]},
    {"name": "Adil Bouzid", "email": "adil.bouzid@outlook.com", "phone": "+212 6 82 11 95 47", "plan": "Standard", "start": date(2026, 9, 28), "end": date(2027, 1, 8), "status": "Active",
     "history": [(date(2026, 9, 28), "First subscription")], "messages": []},
    {"name": "Lina Sabir", "email": "lina.sabir@gmail.com", "phone": "+212 6 83 46 18 70", "plan": "Basic", "start": date(2026, 10, 1), "end": date(2026, 12, 27), "status": "Active",
     "history": [(date(2026, 10, 1), "First subscription")],
     "messages": [("client", "Je n'arrive plus à ouvrir le chapitre 4, pouvez-vous vérifier ?", datetime(2026, 12, 23, 8, 50)),
                  ("admin", "C'est corrigé Lina, vous pouvez réessayer maintenant.", datetime(2026, 12, 23, 9, 16))]},
    {"name": "Karim Daoudi", "email": "karim.daoudi@gmail.com", "phone": "+212 6 84 73 52 06", "plan": "Standard", "start": date(2026, 10, 3), "end": date(2027, 2, 3), "status": "Active",
     "history": [(date(2026, 10, 3), "First subscription")], "messages": []},
    {"name": "Sara El Mernissi", "email": "sara.elmernissi@gmail.com", "phone": "+212 6 85 29 84 31", "plan": "Premium", "start": date(2026, 10, 6), "end": date(2027, 1, 16), "status": "Active",
     "history": [(date(2026, 10, 6), "First subscription")], "messages": []},
    {"name": "Othmane Berrada", "email": "othmane.berrada@outlook.com", "phone": "+212 6 86 60 13 92", "plan": "Basic", "start": date(2026, 10, 8), "end": date(2026, 12, 8), "status": "Churned",
     "history": [(date(2026, 10, 8), "First subscription"), (date(2026, 12, 8), "Cancel Subscription")], "messages": []},
    {"name": "Ines Tahiri", "email": "ines.tahiri@gmail.com", "phone": "+212 6 87 05 41 28", "plan": "Standard", "start": date(2026, 10, 10), "end": date(2027, 1, 25), "status": "Active",
     "history": [(date(2026, 10, 10), "First subscription")], "messages": []},
    {"name": "Walid Sekkat", "email": "walid.sekkat@gmail.com", "phone": "+212 6 88 92 27 53", "plan": "Premium", "start": date(2026, 10, 13), "end": date(2027, 2, 13), "status": "Active",
     "history": [(date(2026, 10, 13), "First subscription")], "messages": []},
    {"name": "Douae Lamrani", "email": "douae.lamrani@student.um5.ac.ma", "phone": "+212 6 89 34 76 15", "plan": "Standard", "start": date(2026, 10, 15), "end": date(2026, 12, 29), "status": "Active",
     "history": [(date(2026, 10, 15), "First subscription")],
     "messages": [("client", "Le paiement par virement est-il possible pour le renouvellement ?", datetime(2026, 12, 24, 17, 40)),
                  ("admin", "Oui Douae, vous pouvez régler par virement ou par carte.", datetime(2026, 12, 24, 18, 5))]},
    {"name": "Nabil Kettani", "email": "nabil.kettani@gmail.com", "phone": "+212 6 90 17 58 64", "plan": "Basic", "start": date(2026, 10, 18), "end": date(2027, 1, 18), "status": "Active",
     "history": [(date(2026, 10, 18), "First subscription")], "messages": []},
    {"name": "Meryem Fassi Fihri", "email": "meryem.fassifihri@gmail.com", "phone": "+212 6 91 48 03 77", "plan": "Premium", "start": date(2026, 10, 21), "end": date(2027, 2, 21), "status": "Reactivated",
     "history": [(date(2026, 10, 21), "First subscription"), (date(2026, 11, 18), "Cancel Subscription"), (date(2026, 12, 12), "Renew")], "messages": []},
    {"name": "Tarik Zniber", "email": "tarik.zniber@outlook.com", "phone": "+212 6 92 26 69 40", "plan": "Standard", "start": date(2026, 10, 23), "end": date(2027, 1, 23), "status": "Active",
     "history": [(date(2026, 10, 23), "First subscription")], "messages": []},
    {"name": "Hajar Bennouna", "email": "hajar.bennouna@gmail.com", "phone": "+212 6 93 81 14 25", "plan": "Basic", "start": date(2026, 10, 26), "end": date(2027, 1, 6), "status": "Active",
     "history": [(date(2026, 10, 26), "First subscription")], "messages": []},
    {"name": "Ayman Skalli", "email": "ayman.skalli@gmail.com", "phone": "+212 6 94 55 90 18", "plan": "Standard", "start": date(2026, 10, 29), "end": date(2026, 12, 19), "status": "Churned",
     "history": [(date(2026, 10, 29), "First subscription"), (date(2026, 12, 19), "Cancel Subscription")],
     "messages": [("client", "Je reprends les cours plus tard, merci.", datetime(2026, 12, 18, 21, 3))]},
    {"name": "Siham Benkirane", "email": "siham.benkirane@gmail.com", "phone": "+212 6 95 12 37 81", "plan": "Premium", "start": date(2026, 11, 2), "end": date(2027, 2, 2), "status": "Active",
     "history": [(date(2026, 11, 2), "First subscription")], "messages": []},
    {"name": "Rayan El Harti", "email": "rayan.elharti@outlook.com", "phone": "+212 6 96 74 28 09", "plan": "Basic", "start": date(2026, 11, 4), "end": date(2027, 1, 4), "status": "Active",
     "history": [(date(2026, 11, 4), "First subscription")], "messages": []},
    {"name": "Fatima Zahra Mouline", "email": "fatimazahra.mouline@gmail.com", "phone": "+212 6 97 39 61 52", "plan": "Standard", "start": date(2026, 11, 6), "end": date(2026, 12, 26), "status": "Active",
     "history": [(date(2026, 11, 6), "First subscription")],
     "messages": [("client", "Mon accès expire aujourd'hui, je peux encore suivre le live de ce soir ?", datetime(2026, 12, 26, 8, 14)),
                  ("admin", "Oui, votre accès reste ouvert jusqu'à minuit. Souhaitez-vous renouveler ?", datetime(2026, 12, 26, 8, 42))]},
    {"name": "Issam Rahmouni", "email": "issam.rahmouni@gmail.com", "phone": "+212 6 98 20 45 73", "plan": "Premium", "start": date(2026, 11, 9), "end": date(2027, 2, 9), "status": "Active",
     "history": [(date(2026, 11, 9), "First subscription")], "messages": []},
    {"name": "Chaimae Jabri", "email": "chaimae.jabri@student.um5.ac.ma", "phone": "+212 6 99 63 17 34", "plan": "Standard", "start": date(2026, 11, 11), "end": date(2027, 1, 11), "status": "Active",
     "history": [(date(2026, 11, 11), "First subscription")], "messages": []},
    {"name": "Mehdi Sekkat", "email": "mehdi.sekkat@gmail.com", "phone": "+212 6 61 85 02 46", "plan": "Basic", "start": date(2026, 11, 13), "end": date(2027, 1, 13), "status": "Active",
     "history": [(date(2026, 11, 13), "First subscription")], "messages": []},
    {"name": "Asmae Tazi", "email": "asmae.tazi@gmail.com", "phone": "+212 6 62 40 78 19", "plan": "Premium", "start": date(2026, 11, 16), "end": date(2027, 2, 16), "status": "Active",
     "history": [(date(2026, 11, 16), "First subscription")], "messages": []},
    {"name": "Soufiane Amrani", "email": "soufiane.amrani@outlook.com", "phone": "+212 6 63 27 54 90", "plan": "Standard", "start": date(2026, 11, 18), "end": date(2027, 1, 2), "status": "Active",
     "history": [(date(2026, 11, 18), "First subscription")],
     "messages": [("client", "Je confirme le renouvellement pour janvier.", datetime(2026, 12, 25, 13, 27))]},
    {"name": "Nada Bennis", "email": "nada.bennis@gmail.com", "phone": "+212 6 64 16 83 55", "plan": "Basic", "start": date(2026, 11, 20), "end": date(2027, 1, 20), "status": "Active",
     "history": [(date(2026, 11, 20), "First subscription")], "messages": []},
    {"name": "Hicham Kadiri", "email": "hicham.kadiri@gmail.com", "phone": "+212 6 65 58 31 07", "plan": "Standard", "start": date(2026, 11, 23), "end": date(2026, 12, 23), "status": "Churned",
     "history": [(date(2026, 11, 23), "First subscription"), (date(2026, 12, 23), "Cancel Subscription")], "messages": []},
    {"name": "Loubna Cherkaoui", "email": "loubna.cherkaoui@gmail.com", "phone": "+212 6 66 09 72 38", "plan": "Premium", "start": date(2026, 11, 25), "end": date(2027, 2, 25), "status": "Active",
     "history": [(date(2026, 11, 25), "First subscription")], "messages": []},
    {"name": "Anass Ouazzani", "email": "anass.ouazzani@outlook.com", "phone": "+212 6 67 44 19 62", "plan": "Standard", "start": date(2026, 11, 27), "end": date(2027, 1, 27), "status": "Reactivated",
     "history": [(date(2026, 8, 12), "First subscription"), (date(2026, 10, 12), "Cancel Subscription"), (date(2026, 11, 27), "Renew")], "messages": []},
    {"name": "Salma Hajji", "email": "salma.hajji@gmail.com", "phone": "+212 6 68 71 46 20", "plan": "Basic", "start": date(2026, 11, 29), "end": date(2027, 1, 29), "status": "Active",
     "history": [(date(2026, 11, 29), "First subscription")], "messages": []},
    {"name": "Yassine Mansouri", "email": "yassine.mansouri@gmail.com", "phone": "+212 6 69 33 85 14", "plan": "Standard", "start": date(2026, 12, 1), "end": date(2027, 2, 1), "status": "Active",
     "history": [(date(2026, 12, 1), "First subscription")],
     "messages": [("client", "Bonjour, je viens de m'inscrire. Où trouver le planning des lives ?", datetime(2026, 12, 1, 15, 8)),
                  ("admin", "Bienvenue Yassine, le planning est dans l'espace Élève, rubrique Agenda.", datetime(2026, 12, 1, 15, 36))]},
    {"name": "Ibtissam Alaoui", "email": "ibtissam.alaoui@gmail.com", "phone": "+212 6 70 52 10 83", "plan": "Premium", "start": date(2026, 12, 3), "end": date(2027, 3, 3), "status": "Active",
     "history": [(date(2026, 12, 3), "First subscription")], "messages": []},
    {"name": "Omar Filali", "email": "omar.filali@outlook.com", "phone": "+212 6 71 28 64 47", "plan": "Basic", "start": date(2026, 12, 5), "end": date(2027, 1, 5), "status": "Active",
     "history": [(date(2026, 12, 5), "First subscription")], "messages": []},
    {"name": "Kenza Idrissi", "email": "kenza.idrissi@gmail.com", "phone": "+212 6 72 95 37 01", "plan": "Standard", "start": date(2026, 12, 7), "end": date(2027, 2, 7), "status": "Active",
     "history": [(date(2026, 12, 7), "First subscription")], "messages": []},
    {"name": "Bilal Sqalli", "email": "bilal.sqalli@gmail.com", "phone": "+212 6 73 14 58 69", "plan": "Premium", "start": date(2026, 12, 9), "end": date(2027, 3, 9), "status": "Active",
     "history": [(date(2026, 12, 9), "First subscription")], "messages": []},
    {"name": "Mariam Benjelloun", "email": "mariam.benjelloun@student.um5.ac.ma", "phone": "+212 6 74 67 22 95", "plan": "Standard", "start": date(2026, 12, 11), "end": date(2027, 1, 11), "status": "Active",
     "history": [(date(2026, 12, 11), "First subscription")], "messages": []},
    {"name": "Ayoub Naciri", "email": "ayoub.naciri@gmail.com", "phone": "+212 6 75 80 49 16", "plan": "Basic", "start": date(2026, 12, 13), "end": date(2027, 1, 13), "status": "Active",
     "history": [(date(2026, 12, 13), "First subscription")], "messages": []},
    {"name": "Zineb Berrada", "email": "zineb.berrada@gmail.com", "phone": "+212 6 76 03 71 28", "plan": "Premium", "start": date(2026, 12, 15), "end": date(2027, 3, 15), "status": "Active",
     "history": [(date(2026, 12, 15), "First subscription")], "messages": []},
    {"name": "Hamza El Fassi", "email": "hamza.elfassi@outlook.com", "phone": "+212 6 77 46 15 53", "plan": "Standard", "start": date(2026, 12, 17), "end": date(2027, 2, 17), "status": "Active",
     "history": [(date(2026, 12, 17), "First subscription")], "messages": []},
    {"name": "Salma Chraibi", "email": "salma.chraibi@gmail.com", "phone": "+212 6 78 21 90 34", "plan": "Basic", "start": date(2026, 12, 19), "end": date(2027, 1, 19), "status": "Active",
     "history": [(date(2026, 12, 19), "First subscription")], "messages": []},
    {"name": "Reda Tazi", "email": "reda.tazi@gmail.com", "phone": "+212 6 79 58 06 42", "plan": "Standard", "start": date(2026, 12, 21), "end": date(2027, 1, 21), "status": "Active",
     "history": [(date(2026, 12, 21), "First subscription")], "messages": []},
    {"name": "Nora Amrani", "email": "nora.amrani@gmail.com", "phone": "+212 6 80 12 73 65", "plan": "Premium", "start": date(2026, 12, 23), "end": date(2027, 3, 23), "status": "Active",
     "history": [(date(2026, 12, 23), "First subscription")],
     "messages": [("client", "Merci pour l'accueil, le premier live était très clair.", datetime(2026, 12, 24, 20, 18))]},
    {"name": "Adam Bennani", "email": "adam.bennani@gmail.com", "phone": "+212 6 81 39 57 08", "plan": "Standard", "start": date(2026, 12, 24), "end": date(2027, 1, 24), "status": "Active",
     "history": [(date(2026, 12, 24), "First subscription")], "messages": []},
]

# Factures liées aux formules : payées, partielles, en retard ou à venir.
INVOICES = [
    {"subscriber": 1, "total": Decimal("199.00"), "due": date(2026, 12, 3), "created": date(2026, 11, 28), "payments": [(Decimal("199.00"), date(2026, 12, 1), "Carte")]},
    {"subscriber": 4, "total": Decimal("99.00"), "due": date(2026, 12, 28), "created": date(2026, 12, 20), "payments": []},
    {"subscriber": 5, "total": Decimal("199.00"), "due": date(2026, 11, 6), "created": date(2026, 11, 6), "payments": [(Decimal("199.00"), date(2026, 11, 6), "Virement")]},
    {"subscriber": 9, "total": Decimal("99.00"), "due": date(2026, 12, 14), "created": date(2026, 12, 8), "payments": [(Decimal("99.00"), date(2026, 12, 12), "Espèces")]},
    {"subscriber": 11, "total": Decimal("199.00"), "due": date(2026, 12, 23), "created": date(2026, 12, 16), "payments": [(Decimal("100.00"), date(2026, 12, 18), "Carte")]},
    {"subscriber": 15, "total": Decimal("199.00"), "due": date(2026, 12, 31), "created": date(2026, 12, 22), "payments": []},
    {"subscriber": 17, "total": Decimal("99.00"), "due": date(2026, 12, 2), "created": date(2026, 12, 2), "payments": [(Decimal("99.00"), date(2026, 12, 2), "Carte")]},
    {"subscriber": 21, "total": Decimal("199.00"), "due": date(2026, 12, 10), "created": date(2026, 12, 1), "payments": [(Decimal("199.00"), date(2026, 12, 4), "Virement")]},
    {"subscriber": 23, "total": Decimal("49.00"), "due": date(2026, 12, 20), "created": date(2026, 12, 13), "payments": []},
    {"subscriber": 25, "total": Decimal("199.00"), "due": date(2026, 12, 16), "created": date(2026, 12, 10), "payments": [(Decimal("199.00"), date(2026, 12, 15), "Carte")]},
    {"subscriber": 29, "total": Decimal("99.00"), "due": date(2026, 12, 29), "created": date(2026, 12, 21), "payments": [(Decimal("50.00"), date(2026, 12, 24), "Virement")]},
    {"subscriber": 31, "total": Decimal("199.00"), "due": date(2026, 12, 12), "created": date(2026, 12, 12), "payments": [(Decimal("199.00"), date(2026, 12, 12), "Carte")]},
    {"subscriber": 35, "total": Decimal("199.00"), "due": date(2026, 12, 18), "created": date(2026, 12, 11), "payments": [(Decimal("199.00"), date(2026, 12, 17), "Espèces")]},
    {"subscriber": 37, "total": Decimal("99.00"), "due": date(2026, 12, 26), "created": date(2026, 12, 19), "payments": []},
    {"subscriber": 42, "total": Decimal("99.00"), "due": date(2027, 1, 2), "created": date(2026, 12, 24), "payments": []},
    {"subscriber": 48, "total": Decimal("99.00"), "due": date(2026, 12, 8), "created": date(2026, 12, 1), "payments": [(Decimal("99.00"), date(2026, 12, 1), "Carte")]},
    {"subscriber": 49, "total": Decimal("199.00"), "due": date(2026, 12, 10), "created": date(2026, 12, 3), "payments": [(Decimal("199.00"), date(2026, 12, 3), "Virement")]},
    {"subscriber": 59, "total": Decimal("199.00"), "due": date(2026, 12, 30), "created": date(2026, 12, 23), "payments": [(Decimal("199.00"), date(2026, 12, 23), "Carte")]},
]


def seed_if_empty(db: Session) -> None:
    """Insère les données réalistes si la base est vide."""
    if db.scalar(select(Plan.name).limit(1)):
        return

    for name, price, description in PLANS:
        db.add(Plan(name=name, price=price, description=description))
    db.flush()

    created = []
    for item in SUBSCRIBERS:
        subscriber = Subscriber(
            name=item["name"],
            email=item["email"],
            phone=item["phone"],
            plan=item["plan"],
            start_date=item["start"],
            end_date=item["end"],
            status=item["status"],
        )
        db.add(subscriber)
        db.flush()
        for day, event in item["history"]:
            db.add(HistoryEvent(subscriber_id=subscriber.id, date=day, event=event))
        for sender, text, created_at in item["messages"]:
            status = "received" if sender == "client" else "sent"
            db.add(Message(subscriber_id=subscriber.id, sender=sender, text=text, created_at=created_at, status=status))
        created.append(subscriber)

    for item in INVOICES:
        subscriber = created[item["subscriber"] - 1]
        invoice = Invoice(
            subscriber_id=subscriber.id,
            total=item["total"],
            due_date=item["due"],
            created_at=item["created"],
        )
        db.add(invoice)
        db.flush()
        for amount, day, method in item["payments"]:
            db.add(Payment(invoice_id=invoice.id, amount=amount, date=day, method=method))
            db.add(HistoryEvent(
                subscriber_id=subscriber.id,
                date=day,
                event="Paiement : " + f"{amount:.2f}".replace(".", ",") + " DH",
            ))

    db.commit()


TEMPLATES = [
    ("Rappel d'expiration", "reminder", "Bonjour {prenom}, votre abonnement {formule} expire le {expiration}. Renouvelez-le pour {prix}/mois afin de garder l'accès à vos cours."),
    ("Bienvenue", "welcome", "Bienvenue sur SmartAbo {prenom} ! Votre accès {formule} est actif jusqu'au {expiration}."),
    ("Retour des anciens abonnés", "promotion", "Bonjour {prenom}, de nouveaux cours vous attendent. Réactivez votre formule {formule} pour {prix}/mois."),
    ("Newsletter mensuelle", "newsletter", "Bonjour {prenom}, découvrez les nouveautés du mois sur la plateforme SmartAbo."),
]


def seed_whatsapp(db: Session) -> None:
    """Ajoute les modèles de messages, les réglages IA et les contextes de conversation."""
    get_ai_settings(db)
    if not db.scalar(select(MessageTemplate.id).limit(1)):
        for name, category, message in TEMPLATES:
            db.add(MessageTemplate(name=name, category=category, message=message))

    known = set(db.scalars(select(Conversation.subscriber_id)).all())
    messages = db.scalars(select(Message).order_by(Message.created_at, Message.id)).all()
    for message in messages:
        if message.subscriber_id and message.subscriber_id not in known:
            remember(db, message.subscriber, message)
    db.commit()

