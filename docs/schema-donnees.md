# Schéma des données

À écrire en phase 3 (modèle de données et plan de tâches), à partir du
[cadrage](cadrage.md) et des hypothèses H1 à H31. Il dira, table par table :
colonnes, types, contraintes, index, et l'hypothèse qui justifie chacune.

Déjà fixé en phase 2 :
- l'utilisateur est `comptes.Utilisateur`, qui hérite d'`AbstractUser` sans
  champ ajouté (T3). Il est présent dès la première migration, parce qu'on
  ne peut plus le changer ensuite sans recréer la base. Le rattachement aux
  sites autorisés (H17) viendra s'y ajouter ;
- groupes et droits : `auth.Group` et `auth.Permission` (ADR 0001) ;
- clés primaires en `BigAutoField`, le défaut de Django 6.1.

Ce que la phase 3 devra trancher, au minimum :
- comment le stock se calcule à partir des mouvements, à n'importe quelle
  date, et ce qui est verrouillé pour qu'il ne descende jamais sous zéro (H7) ;
- les opérations, leurs mouvements, leurs deux dates (réelle et de saisie,
  H21) et leur auteur ;
- les quantités en `NUMERIC` à 3 décimales (H15) ;
- les états d'un transfert et le transit (H11) ;
- le journal d'audit des référentiels et des droits ;
- les index pour 1 à 2 millions de mouvements par an (H16).
