# Crée ton assistant vocal

Tu parles, il te répond à voix haute. Il te faut un ordinateur, un navigateur et un micro. [English](tutorial.md)

Le site et n8n sont en anglais. Les boutons gardent donc leur nom anglais ici.

## 1. Inscris-toi

Ouvre le lien de ta classe sur ton ordinateur, pas sur ton téléphone.

<img src="images/join.jpg" alt="La page d'inscription : 1 nom, 2 e-mail, 3 mot de passe, 4 Send request" width="420">

1. Écris ton prénom et ton nom.
2. Écris ton e-mail.
3. Choisis un nouveau mot de passe : au moins 8 caractères, avec un chiffre et une majuscule.
4. Clique sur **Send request** et laisse la page ouverte. Dès que ta demande est acceptée, la suite s'ouvre toute seule.

## 2. Parle-lui

![La page Talk : 1 Start listening, 2 la zone de texte, 3 Open n8n](../platform/dashboard/app/static/guide-talk.jpg)

1. Clique sur **Start listening** et autorise le micro. Pose une question en anglais, puis arrête de parler. Il répond.
2. Pas de micro ? Écris ici.
3. Clique sur **Open n8n** pour passer à l'étape 3.

## 3. Personnalise-le

Voici ton workflow. Double-clique sur **Brain**.

![Le workflow, avec Brain entouré](../platform/dashboard/app/static/guide-workflow.jpg)

![La fenêtre Brain : 1 System Message, 2 la croix](../platform/dashboard/app/static/guide-brain.jpg)

1. Dans **System Message**, écris qui est ton assistant et ce qu'il sait. Invente ton entreprise.
2. Ferme la fenêtre avec la croix.

Un exemple à copier et à modifier. Garde la dernière phrase : plus la réponse est courte, plus elle arrive vite.

```text
You are the assistant of Sweet Corner, a small bakery in Fes. You are friendly.

What you know:
- Open every day from 7 am to 8 pm.
- A baguette costs 2 dirhams, a croissant 4 dirhams.
- Birthday cakes must be ordered two days before.

If you don't know something, say so. Always answer in English, in one or two short sentences, 25 words at most, with no lists.
```

**Tu veux qu'il parle français ?** Écris tout en français dans **Brain** et termine par : « Réponds toujours en français, en une ou deux phrases courtes, 25 mots maximum, sans liste. » Puis ouvre **Mouth** et remplace `warm-flame` par `ff_siwis`, la voix française.

## 4. Publie

Sans cette étape, tes changements ne servent à rien.

| 1. Clique sur **Publish** en haut à droite | 2. Clique encore sur **Publish** |
|---|---|
| ![Le bouton Publish](../platform/dashboard/app/static/guide-publish.jpg) | ![Le deuxième bouton Publish](../platform/dashboard/app/static/guide-publish2.jpg) |

## 5. Parle à ton assistant

Retourne sur la page **Talk** et pose une question sur ton entreprise. Pour changer quelque chose, refais les étapes 3 et 4.

![L'assistant donne les prix et les horaires de la boulangerie](../platform/dashboard/app/static/guide-changed.jpg)

## En cas de problème

| Ce que tu vois | Ce que tu fais |
|---|---|
| Il ne t'entend pas | Clique sur l'icône à côté de l'adresse du site, autorise le micro et recharge la page. |
| Il répond encore comme avant | Tu as oublié de publier. Refais l'étape 4. |
| Il réagit aux gens autour | Décoche **Hands-free** et appuie sur le bouton à chaque question. |
| Il entend sa propre voix | Mets un casque ou des écouteurs. |
| Le site affiche « AI is off » | Préviens la personne qui gère le site. |

Sur le site, la page **Documentation** (en anglais) explique le reste : la mémoire, les autres voix, les tableaux de commandes ou de prix, le mode veille, et comment rendre ton travail.
