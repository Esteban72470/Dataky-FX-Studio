'use strict';

const form = document.querySelector('form');
const input = document.querySelector('#key');
const message = document.querySelector('#message');
const submit = form.querySelector('button');

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  submit.disabled = true;
  message.textContent = '';
  try {
    const response = await fetch(form.action, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key: input.value.trim() }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    input.value = '';
    window.location.replace('/');
  } catch (error) {
    message.textContent = error.message || 'L’activation a échoué.';
    input.focus();
  } finally {
    submit.disabled = false;
  }
});
