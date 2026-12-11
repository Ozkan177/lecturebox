import { InteractionRequiredAuthError, PublicClientApplication } from "@azure/msal-browser";
import { config } from "./config";

// The API accepts only access tokens for this scope (checked in backend/app/auth.py).
export const apiScope = `api://${config.clientId}/access_as_user`;

const msal = new PublicClientApplication({
  auth: {
    clientId: config.clientId,
    authority: `https://login.microsoftonline.com/${config.tenantId}`,
    // Must match a SPA redirect URI of the Entra app (infra/entra): origin + "/".
    redirectUri: `${window.location.origin}/`,
    postLogoutRedirectUri: `${window.location.origin}/`,
  },
  cache: { cacheLocation: "sessionStorage" },
});

/** Finishes a pending redirect sign-in and returns the signed-in account (or null). */
export async function initAuth() {
  await msal.initialize();
  const result = await msal.handleRedirectPromise();
  const account = result?.account ?? msal.getAllAccounts()[0] ?? null;
  if (account) msal.setActiveAccount(account);
  return account;
}

export function signIn() {
  return msal.loginRedirect({ scopes: [apiScope] });
}

export function signOut() {
  return msal.logoutRedirect({ account: msal.getActiveAccount() });
}

/** Returns an access token for the API, renewing it silently when possible. */
export async function getAccessToken() {
  const request = { scopes: [apiScope], account: msal.getActiveAccount() };
  try {
    return (await msal.acquireTokenSilent(request)).accessToken;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      await msal.acquireTokenRedirect(request);
    }
    throw error;
  }
}
