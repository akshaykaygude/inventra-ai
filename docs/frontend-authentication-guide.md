# Frontend authentication

Sign in with the existing Admin email and password. The frontend uses the
OAuth2 form contract and verifies the current Admin before showing protected
content. The access token remains in memory. Reloading the tab requires
reauthentication.

A 401 from the active session clears the token and protected query cache.
Signing out performs the same cleanup. The backend continues to enforce
all permissions and validates the Admin on protected routes.
