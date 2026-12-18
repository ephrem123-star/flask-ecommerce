// static/js/cart.js - improved
async function loadCart() {
  const res = await fetch('/api/cart', {cache:'no-store'});
  if (res.status === 401) {
    alert('Please login to view your cart.');
    window.location = '/login';
    return;
  }
  const j = await res.json();
  if (!j.success) {
    document.getElementById('cart-area').innerHTML = '<p class="empty">Could not load cart.</p>';
    return;
  }
  const items = j.items || [];
  const total = j.total || 0;
  const container = document.getElementById('cart-area');

  if (items.length === 0) {
    container.innerHTML = '<p class="empty">Your cart is empty. <a href="/">Go shopping</a></p>';
    document.getElementById('checkout-area').style.display = 'none';
    return;
  }

  let html = '<table class="cart-table"><thead><tr><th>Product</th><th>Price</th><th>Qty</th><th>Subtotal</th><th>Action</th></tr></thead><tbody>';
  items.forEach(it => {
    const img = productImageUrl(it.image);
    html += `<tr data-pid="${it.product_id}">
        <td style="display:flex; gap:12px; align-items:center;">
          <img src="${escapeHtml(img)}" alt="${escapeHtml(it.title)}">
          <div>
           <div style="font-weight:600">${escapeHtml(it.title)}</div>
           <div style="font-size:12px;color:#666">${escapeHtml(it.description ? it.description.substring(0,90) : '')}</div>
          </div>
        </td>
        <td>birr ${it.price.toFixed(2)}</td>
        <td><input class="qty-input" type="number" min="0" value="${it.quantity}" data-pid="${it.product_id}"></td>
        <td>birr ${it.subtotal.toFixed(2)}</td>
        <td><button class="remove-btn" data-pid="${it.product_id}">Remove</button></td>
    </tr>`;
  });
  html += `</tbody></table>`;
  container.innerHTML = html;

  // show checkout area
  document.getElementById('checkout-area').style.display = 'flex';
  document.getElementById('checkout-total').textContent = `Total: birr ${total.toFixed(2)}`;
  const checkoutBtn = document.getElementById('checkout-btn');
  checkoutBtn.disabled = total <= 0;
  checkoutBtn.classList.toggle('btn-disabled', total <= 0);

  // events
  document.querySelectorAll('.qty-input').forEach(input => {
    let timer = null;
    input.addEventListener('input', (e) => {
      // debounce a bit
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => handleQtyChange(e.target), 400);
    });
    input.addEventListener('change', (e) => handleQtyChange(e.target));
  });

  async function handleQtyChange(target) {
    const pid = target.dataset.pid;
    let qty = parseInt(target.value) || 0;
    // update on server
    await fetch('/api/cart/update', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({product_id: pid, quantity: qty})
    });
    loadCart();
  }

  document.querySelectorAll('.remove-btn').forEach(btn => {
    btn.addEventListener('click', async (e) => {
      const pid = e.currentTarget.dataset.pid;
      if (!confirm('Remove this item from cart?')) return;
      await fetch('/api/cart/remove', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({product_id: pid})
      });
      loadCart();
    });
  });

  document.getElementById('continue-shopping').addEventListener('click', () => {
    window.location = '/';
  });

  document.getElementById('checkout-btn').addEventListener('click', () => {
    // placeholder: go to checkout page (we'll implement next)
    window.location = '/checkout';
  });
}

function productImageUrl(image) {
  if (!image) return '/static/products/eco.png';

  const imagePath = String(image).trim().replace(/\\/g, '/');
  if (/^https?:\/\//i.test(imagePath)) return imagePath;

  const filename = imagePath
    .replace(/^\/?static\/products\//i, '')
    .replace(/^\/?products\//i, '')
    .replace(/^\/+/, '');
  return `/static/products/${filename}`;
}

// safe html escape
function escapeHtml(text) {
  if (!text) return '';
  return text.replace(/[&<>"']/g, function(m) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]); });
}

document.addEventListener('DOMContentLoaded', loadCart);
