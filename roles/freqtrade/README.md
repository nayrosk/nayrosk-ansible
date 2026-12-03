# freqtrade

Runs the Alif trading bot ([Freqtrade](https://www.freqtrade.io/), strategies in `nayrosk/alif`) as a rootless
Podman quadlet of the operator account, from the image `nayrosk/alif` publishes on every merge into `main`
(`ghcr.io/nayrosk/alif:latest`). The podman auto-update timer of the operator follows that tag: strategies deploy
without this role, which pins no strategy version and no Freqtrade release. It and serves FreqUI and the REST API through a Caddy site of its own. Used
by `playbooks/install_freqtrade.yml` on hosts of the `freqtrade` group.

## What it does

1. Fails with "Run playbooks/install_base.yml first." when the operator quadlet directory or the operator
   `~/.caddy/sites.d` directory is missing, and asks for `podman_monitoring_caddy_extra_ports` when the Caddy
   quadlet does not publish `freqtrade_ui_port`.
2. Fails before any change when the API password, the JWT signing key or the websocket token is missing or too
   short. The message names the vault variables and never shows the values.
3. As the operator:
   - creates `~/.freqtrade` and `~/.freqtrade/user_data` (0700);
   - writes the registry login `~/.freqtrade/registry-auth.json` (0600) when `freqtrade_registry_password` is not
     empty;
   - renders `~/.freqtrade/user_data/config.secrets.json` (0600): dry run, trade database, Hyperliquid API wallet,
     Telegram, API server;
   - pulls `freqtrade_image` when it is missing;
   - installs `~/.config/containers/systemd/freqtrade.container`: `freqtrade_image` with
     `AutoUpdate=<freqtrade_auto_update>` and the registry login as its auto-update auth file, the writable
     `user_data`, the API on `127.0.0.1:<freqtrade_api_port>`, `UserNS=keep-id:uid=1000,gid=1000` so the bot writes
     its files as the operator, health check on `/api/v1/ping`;
   - sets the calendar of `podman-auto-update.timer` to `freqtrade_auto_update_calendar` (drop-in
     `10-freqtrade.conf`) and enables it. On a new image of the tag, podman restarts the unit, and rolls back to
     the previous image when the new one fails to start;
   - restarts the unit when the secrets or the quadlet changed, starts it and waits for the API.
4. Installs the Caddy site `~/.caddy/sites.d/freqtrade.caddy` through the `podman_monitoring` route entry point
   (`podman_monitoring_route_type: site`): HTTPS on `freqtrade_ui_port` with the local_ca certificate, JSON access
   log `~/.caddy/logs/freqtrade-access.log`, proxy to the API. FreqUI references its files from the root
   (`/assets`, `/trade`), so it cannot live under a path of the main site.
5. Allows `freqtrade_ui_port`/tcp in UFW.
6. Installs the fail2ban filter `freqtrade-auth.conf` and the jail `jail.d/20-freqtrade.local`: a 401 answer to
   `POST /api/v1/token/login` counts as a failure; other 401 answers do not (FreqUI renews expired tokens on 401).
   Ban settings come from the `[DEFAULT]` section of the fail2ban role.

## Trading safety

- `freqtrade_dry_run` defaults to true. Going live is a change of that variable, decided by the operator.
- Use a Hyperliquid API wallet: it signs orders for the main account and cannot withdraw. Fund the main account
  with the trading capital only.
- The strategy places its stop loss on the exchange. Stopping or restarting the unit leaves open orders in place,
  and the trade database in `~/.freqtrade/user_data` lets the bot resume its open trades. This holds for the
  restarts of podman auto-update too: a merge in `nayrosk/alif` reaches the running bot within
  `freqtrade_auto_update_calendar`, so backtest a strategy before merging it.

## Requirements

- `playbooks/install_base.yml` ran on the host, with `freqtrade_ui_port` (8443 by default) in
  `podman_monitoring_caddy_extra_ports`.
- Vault variables: `vault_freqtrade_registry_password` (private image), `vault_freqtrade_hyperliquid_wallet_address`,
  `vault_freqtrade_hyperliquid_private_key`, `vault_freqtrade_telegram_token`, `vault_freqtrade_telegram_chat_id`,
  `vault_freqtrade_api_password`, `vault_freqtrade_api_jwt_secret_key`, `vault_freqtrade_api_ws_token`.

## Variables

<!-- BEGIN VARIABLES -->
| Variable | Type | Default | Required | Description |
| --- | --- | --- | --- | --- |
| `freqtrade_image` | str | `ghcr.io/nayrosk/alif:latest` | no | Bot image, with the configuration at `/alif/user_data/config.json` and the strategies in `/alif/user_data/strategies/`. `nayrosk/alif` publishes it on every merge into `main`. The role pulls it when missing; podman auto-update pulls later versions of the tag. |
| `freqtrade_auto_update` | str | `registry` | no | podman auto-update policy of the container. `registry` follows the tag on its registry, `local` an image built on the host. |
| `freqtrade_auto_update_calendar` | str | `*:0/15` | no | systemd calendar of the podman auto-update timer of `freqtrade_user`, the longest delay between a merge in `nayrosk/alif` and the bot running it. Applies to every container of that account with an auto-update policy. |
| `freqtrade_registry_username` | str | `nayrosk` | no | Login on the registry of `freqtrade_image`. |
| `freqtrade_registry_password` | str | secret | no | Password on the registry of `freqtrade_image`. Empty skips the login, for a public or local image. For GHCR, a classic GitHub token with the `read:packages` scope only. The role default aliases the vault variable `vault_freqtrade_registry_password`, empty when it is absent. |
| `freqtrade_dry_run` | bool | `true` | no | Simulated trading on live prices. Set to false only to trade real funds. The trade database differs between the two modes (`tradesv3.dryrun.sqlite` and `tradesv3.sqlite`). |
| `freqtrade_dry_run_wallet` | float | `1000` | no | Starting balance of the simulated wallet, in the stake currency of the strategy configuration. |
| `freqtrade_hyperliquid_wallet_address` | str | secret | yes | Address of the Hyperliquid main account. The role default aliases the vault variable `vault_freqtrade_hyperliquid_wallet_address`. |
| `freqtrade_hyperliquid_private_key` | str | secret | yes | Private key of a Hyperliquid API wallet authorized on the main account. It can trade, not withdraw. The role default aliases the vault variable `vault_freqtrade_hyperliquid_private_key`. |
| `freqtrade_telegram_enabled` | bool | `true` | no | Telegram notifications and commands. When false, the Telegram variables are not read. |
| `freqtrade_telegram_token` | str | secret | no | Token of the Telegram bot. Required when `freqtrade_telegram_enabled` is true. The role default aliases the vault variable `vault_freqtrade_telegram_token`, empty when it is absent. |
| `freqtrade_telegram_chat_id` | str | secret | no | Chat that receives the notifications and may send commands. Required when `freqtrade_telegram_enabled` is true. The role default aliases the vault variable `vault_freqtrade_telegram_chat_id`, empty when it is absent. |
| `freqtrade_api_username` | str | `alif` | no | Login of the REST API and FreqUI. |
| `freqtrade_api_password` | str | secret | yes | Password of the REST API and FreqUI, 16 characters or more. The role default aliases the vault variable `vault_freqtrade_api_password`. |
| `freqtrade_api_jwt_secret_key` | str | secret | yes | Signing key of the API tokens, 32 characters or more. The role default aliases the vault variable `vault_freqtrade_api_jwt_secret_key`. |
| `freqtrade_api_ws_token` | str | secret | yes | Token of the message websocket, 32 characters or more. The role default aliases the vault variable `vault_freqtrade_api_ws_token`. |
| `freqtrade_api_port` | int | `8080` | no | Loopback port the REST API and FreqUI are published on. The container listens on 8080. |
| `freqtrade_ui_port` | int | `8443` | no | Port of the Caddy site serving FreqUI over HTTPS with the local_ca certificate. Must be listed in `podman_monitoring_caddy_extra_ports`. |
| `freqtrade_user` | str | `{{ operator_user_name \| default('operator') }}` | no | Rootless account running the bot. Falls back to `operator` without the operator_user role. |
| `freqtrade_user_uid` | int | `{{ operator_user_uid \| default(10000) }}` | no | Numeric id of `freqtrade_user`. Falls back to 10000 without the operator_user role. |
| `freqtrade_user_home` | str | `{{ operator_user_home \| default('/home/' ~ freqtrade_user...` (truncated, see `defaults/main.yml`) | no | Home directory of `freqtrade_user`. |
| `freqtrade_caddy_user_home` | str | `{{ operator_user_home \| default('/home/' ~ (operator_user...` (truncated, see `defaults/main.yml`) | no | Home directory of the operator account that runs Caddy. When the inventory overrides `podman_monitoring_user_home`, set this variable to the same value. |
<!-- END VARIABLES -->
