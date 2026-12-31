// Browser module served on the gateway origin. Keep the JWT in memory only.
export async function loginInventory(email, password) {
  const response = await fetch('/auth/api/auth/login', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email, password})
  });
  if (!response.ok) throw new Error('Login failed');
  const {token} = await response.json();
  return async productId => {
    const result = await fetch('/inventory/api/inventory/' + encodeURIComponent(productId), {
      headers: {Authorization: 'Bearer ' + token}
    });
    if (!result.ok) throw new Error('Inventory HTTP ' + result.status);
    return result.json();
  };
}
