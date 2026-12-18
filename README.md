# Correcteur d'amortissement

Application Streamlit de calcul et comparaison des amortissements linéaires et dégressifs. La version déployée réserve l'accès aux abonnés actifs : Supabase gère les comptes, Stripe les paiements mensuels et Render l'hébergement.

## Déploiement

1. Crée un projet Supabase et exécute [`supabase/schema.sql`](supabase/schema.sql) dans l'éditeur SQL.
2. Dans Supabase, configure l'URL du site (URL Configuration) avec l'adresse publique de l'app Render une fois celle-ci créée. Récupère l'URL du projet et sa clé `anon`/publishable. Garde la clé `service_role` privée.
3. Dans Stripe, crée le produit et son prix récurrent mensuel. Note l'identifiant du prix (`price_...`) et récupère la clé secrète (`sk_...`).
4. Dans Render, crée un Blueprint à partir de ce dépôt et renseigne les variables demandées pour Supabase et Stripe. Le Blueprint crée deux services web : l'application et l'API de facturation. Une fois les services créés, configure :
   - `APP_URL` dans le service `correcteur-facturation` avec l'URL publique de l'application.
   - `STRIPE_WEBHOOK_SECRET` dans ce même service après avoir créé l'endpoint webhook ci-dessous.
5. Dans Stripe, ajoute un webhook pointant vers `https://<URL-du-service-correcteur-facturation>/webhook`, avec les événements `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated` et `customer.subscription.deleted`. Copie son secret de signature (`whsec_...`) dans `STRIPE_WEBHOOK_SECRET`.
6. Dans le portail client Stripe, active la gestion des abonnements et configure les options d'annulation et de facturation. Puis vérifie le parcours complet avec le mode test Stripe avant d'activer les paiements réels.

Ne place jamais de clés privées dans le dépôt. La clé `SUPABASE_SERVICE_ROLE_KEY`, les clés secrètes Stripe et le secret du webhook doivent rester dans les variables d'environnement privées du service Render de facturation. Le tarif n'est pas fixé par l'application : il est défini par le prix récurrent Stripe relié à `STRIPE_PRICE_ID`.

## Exécution locale

Installe les dépendances avec `pip install -r requirements.txt`, puis définis `SUPABASE_URL`, `SUPABASE_ANON_KEY` et `BILLING_API_URL` pour Streamlit. Lance l'API de facturation dans un terminal avec les variables privées Stripe/Supabase et `APP_URL`, puis démarre `streamlit run app.py` dans un autre. Le traitement des paiements doit être testé en mode test Stripe avant toute mise en production.

## Avant de vendre

Il faut publier des conditions d'utilisation, une politique de confidentialité et une politique de remboursement conformes au pays de l'entreprise, vérifier les obligations fiscales (dont la TVA si applicable), et définir un prix et un support client. L'outil est pédagogique : ses résultats ne remplacent pas la vérification des règles comptables et fiscales locales. La mise en ligne ne garantit ni visiteurs ni revenus.
