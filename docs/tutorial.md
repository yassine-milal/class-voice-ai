# Build your voice assistant

You talk, it answers with a voice. You need a laptop, a browser and a microphone. [Français](tutoriel.fr.md)

## 1. Join

Open the link of your class on your laptop, not on your phone.

<img src="images/join.jpg" alt="The join page: 1 name, 2 email, 3 password, 4 Send request" width="420">

1. Write your first and last name.
2. Write your email.
3. Choose a new password: 8 characters or more, with a number and a capital letter.
4. Click **Send request**, and keep the page open. When you are let in, it continues by itself.

## 2. Talk to it

![The Talk page: 1 Start listening, 2 the message box, 3 Open n8n](../platform/dashboard/app/static/guide-talk.jpg)

1. Click **Start listening** and allow the microphone. Ask something, then stop talking. It answers.
2. No microphone? Type here.
3. Click **Open n8n** when you are ready for step 3.

## 3. Make it your own

This is your workflow. Double-click **Brain**.

![The workflow with Brain marked](../platform/dashboard/app/static/guide-workflow.jpg)

![The Brain window: 1 System Message, 2 the X](../platform/dashboard/app/static/guide-brain.jpg)

1. In **System Message**, write who your assistant is and what it knows. Invent your own business.
2. Close the window with the X.

An example to copy and change. Keep the last line, because short answers are fast answers:

```text
You are the assistant of Sweet Corner, a small bakery in Fes. You are friendly.

What you know:
- Open every day from 7 am to 8 pm.
- A baguette costs 2 dirhams, a croissant 4 dirhams.
- Birthday cakes must be ordered two days before.

If you don't know something, say so. Always answer in English, in one or two short sentences, 25 words at most, with no lists.
```

## 4. Publish

Without this, your changes do nothing.

| 1. Click **Publish** at the top right | 2. Click **Publish** again |
|---|---|
| ![The Publish button](../platform/dashboard/app/static/guide-publish.jpg) | ![The second Publish button](../platform/dashboard/app/static/guide-publish2.jpg) |

## 5. Talk to your own assistant

Go back to the **Talk** page and ask about your business. To change something, repeat steps 3 and 4.

![The assistant answers with the prices and hours of the bakery](../platform/dashboard/app/static/guide-changed.jpg)

## If something goes wrong

| You see | Do this |
|---|---|
| It doesn't hear you | Click the icon next to the address bar, allow the microphone and reload the page. |
| It still gives the old answers | You forgot to publish. Do step 4 again. |
| It reacts to people around you | Turn off **Hands-free** and press the button for each question. |
| It hears its own voice | Use headphones. |
| It says the AI is off | Tell the person who runs the site. |

The site has more under **Documentation**: memory, other voices, tables with orders or prices, a sleep mode, and how to hand in your work.
