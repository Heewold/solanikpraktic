const controls = document.querySelector('#catalog-controls');
const products = document.querySelector('#product-list');
const error = document.querySelector('#catalog-error');
let pendingRequest;
let delay;

async function updateCatalog() {
    pendingRequest?.abort();
    const request = new AbortController();
    pendingRequest = request;
    const parameters = new URLSearchParams(new FormData(controls));
    const pageUrl = '?' + parameters.toString();
    parameters.set('fragment', '1');
    error.hidden = true;

    try {
        const response = await fetch('?' + parameters.toString(), { signal: request.signal });
        if (!response.ok || response.headers.get('X-Catalog-Fragment') !== '1') {
            throw new Error('Catalog response is unavailable');
        }
        const markup = await response.text();
        if (!request.signal.aborted) {
            products.innerHTML = markup;
            window.history.replaceState(null, '', pageUrl);
        }
    } catch (failure) {
        if (!request.signal.aborted) {
            error.hidden = false;
        }
    }
}

function scheduleUpdate() {
    pendingRequest?.abort();
    clearTimeout(delay);
    delay = setTimeout(updateCatalog, 150);
}

controls.addEventListener('input', scheduleUpdate);
controls.addEventListener('submit', (event) => {
    event.preventDefault();
    scheduleUpdate();
});
