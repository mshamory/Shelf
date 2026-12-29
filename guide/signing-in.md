# Signing in

Out of the box, anyone who can reach Shelf can use it. Run it on a network you trust, or
turn on one of these, or both:

- **A password.** Set `SHELF_PASSWORD`, and Shelf asks for it on a sign-in page. You stay
  signed in on that browser for 400 days, or until you choose **Sign out** at the bottom of
  a page. Changing the password signs every browser out. E-reader apps and the browser
  extension send the password instead: give it to the app (any user name will do), and to
  the extension under *Settings*.
- **A login proxy.** If a reverse proxy such as Authelia, Authentik or oauth2-proxy signs you
  in, set `SHELF_AUTH_HEADER` to the header it puts your name in (often `Remote-User`). Set
  `SHELF_TRUSTED_PROXIES` to the address the proxy connects to Shelf from. The default is
  the same machine; for a proxy in another Docker container, use its address or the
  network's range, such as `172.16.0.0/12`. Shelf ignores the header from any other address,
  since anyone could send it.

  E-reader apps and the extension usually can't get past a login page. To use them, also
  set `SHELF_PASSWORD`, and have the proxy let through requests that carry an
  `Authorization` header (or the paths `/opds`, `/api/`, `/covers/` and
  `/novel/*/export.epub`). Shelf checks the password on those itself.

Shelf also uses `SHELF_TRUSTED_PROXIES` to decide whose `X-Forwarded-For` and
`X-Forwarded-Proto` headers to believe, so behind a proxy that serves https, set it even
without a login proxy. The OPDS catalog's links then start with `https://`.

If you run Shelf without a password on your own computer, any website you visit can send it
forms. To refuse those, set `SHELF_ALLOWED_HOSTS` to the names you open Shelf by, separated
by commas, such as `localhost,127.0.0.1`. Shelf then also refuses any other name, so include
every one you use. Behind a reverse proxy, the proxy must pass on the original `Host` header.
It's off by default.

Wrong passwords are limited to 10 every 15 minutes from one address. Shelf keeps the key
that signs its sign-in cookies in `secret_key` in the data folder; deleting it also signs
every browser out.
