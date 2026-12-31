# Lab 9 — Inventory | Résultats finaux

## Q1–3. HPA sur Docker Desktop

HPA répartit les requêtes entre pods sans modifier les ressources individuelles. VPA seul ne crée pas de capacité horizontale. CPU demandé 200m, cible 70 %, bornes 1–6, départ 3 pods par essai.

| Charge | CPU théorique | Calcul | CPU HPA mesuré | Deployment prêt |
|---|---|---|---|---|
| Normale | 40/200 = 20 % | ceil(3 × 20/70) = 1 | 23 % | 1/1 |
| Vente flash | 180/200 = 90 % | ceil(3 × 90/70) = 4 | 93 % | 4/4 |

Simulation CPU dans les pods inventory-lab9:local avec PostgreSQL, sans trafic commercial. Boucle active 4 ou 18 ms par tranche de 100 ms. Mesures ponctuelles kubectl top pods (35/40/46m et 186/118/184m) antérieures aux décisions HPA. Les fenêtres de mesure et le coût du processus expliquent les écarts. Les deux décisions correspondent au calcul. Stabilisation de baisse réduite à zéro uniquement dans le test. Commandes dans le namespace lab9-scale avec kubectl top pods, kubectl get hpa et kubectl get deploy.
MissingEndpoints résolu sur ce noeud local par priorité Hostname et montage en lecture seule de /var/lib/kubelet/pki/kubelet.crt dans Metrics Server avec --kubelet-certificate-authority=/etc/kubelet.crt. APIService True. Renouveler la confiance lors de la rotation du certificat.

## Q4–7. Contrôle HTTP

Accueil public, inscription et connexion publiques. Auth signe en HS256 pour une heure par défaut. Inventory vérifie signature, expiration, émission, sujet, émetteur et audience puis scope, même en accès direct. jti sert à la révocation côté Auth uniquement. Les JWT déjà émis restent utilisables dans Inventory jusqu’à expiration. GET et check pour clients authentifiés, reserve/release pour ADMIN, PUT du disponible pour ADMIN ou partenaire autorisé. Le gateway transmet Authorization.

Docker local via gateway, base SQLite temporaire : inscription 201, login et me 200, GET sans JWT ou JWT invalide 401, GET client 200, PUT client 403. Quatre tests unitaires/ASGI réussis, expiration comprise. Portée Inventory, sans validation des autres domaines de l’équipe ni Kafka.

## Q8–10. Orders vers Inventory

gRPC Check, Reserve et Release transportent les données de stock. Une AC dédiée signe exclusivement le serveur inventory-service et le client Orders avec usages distincts. Chaque service possède sa seule clé et le certificat public de confiance. Check réel réussi avec certificat valide. Sans certificat et avec une autre AC, UNAVAILABLE avant traitement, journaux serveur confirmant respectivement certificat absent et signature invalide. Les flux Kafka et base nécessitent leur propre TLS.

## Q11–12. Partenaires

| Client | Propriétaire | Ressources et limites |
|---|---|---|
| Cabinet comptable | Direction financière | payments:read transactions, aucun remboursement |
| Système de stock | Exploitant | inventory:read et inventory:write sur disponible, aucune réservation |
| Application fournisseur | Fournisseur authentifié | catalog:create et catalog:update avec contrôle du propriétaire côté serveur |


Client Credentials convient au système automatisé sans utilisateur. POST /auth/oauth/token via gateway, Basic avec INVENTORY_CLIENT_ID et INVENTORY_CLIENT_SECRET, formulaire grant_type=client_credentials et scope séparé par espaces. Jeton 900 s. Test réel : inventory:reserve rejeté 400 invalid_scope, read + write 200, PUT /inventory/api/inventory/1 avec {"stock":12} puis GET 200 et valeur 12 confirmée. HTTPS requis hors test local.

## Validation de la version publiée

Image hajar21/inventory-service publiée avec les tags lab9 et latest. Empreinte commune au moment du test :

    sha256:0a91e56727acab09ab80c3620c9a86e4868ca251dad725275317513ea32f79d0

- Quatre tests réussis sans réseau, dont la matrice JWT sur les cinq routes.
- PostgreSQL 16 et Compose : GET sans jeton 401, PUT lecture seule 403, stock négatif 422, réservation par partenaire 403. Check, PUT, GET, reserve et release autorisés 200. Disponible mesuré 12 → 10 → 12. Les trois scénarios mTLS sont confirmés.
- Gateway et Auth du projet collectif avec base Inventory SQLite temporaire : scope reserve refusé 400, jeton de lecture accordé 200, GET 200 et PUT 403.
- Docker Desktop : trois pods Inventory prêts sur trois avec Secrets JWT et TLS. Chaque pod a redémarré une fois lors du démarrage simultané de PostgreSQL et du service. Le guide sépare ces étapes. Les mesures HPA de Q1–3 portent sur la première image locale, avant le montage des certificats.

Les scripts et commandes sont dans le [guide de lancement](INVENTORY-LAB9.md).
