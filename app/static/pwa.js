/* Service workers require HTTPS (localhost is a secure-context exception). */
if ('serviceWorker' in navigator && window.isSecureContext) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', {scope:'/',updateViaCache:'none'})
      .catch(error => console.warn('Mealio PWA: service worker unavailable', error));
  });
}
