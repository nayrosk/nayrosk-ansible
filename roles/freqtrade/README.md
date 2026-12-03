# freqtrade

Runs the Alif trading bot ([Freqtrade](https://www.freqtrade.io/), strategies in `nayrosk/alif`) as a rootless
Podman quadlet of the operator account, and serves FreqUI and the REST API through a Caddy site of its own. Used
by `playbooks/install_freqtrade.yml` on hosts of the `freqtrade` group.

## What it does

1. Fails with "Run playbooks/install_base.yml first." when the operator quadlet directory or the operator
   `~/.caddy/sites.d` directory is missing, and asks for `podman_monitoring_caddy_extra_ports` when the Caddy
   quadlet does not publish `freqtrade_ui_port`.
2. Fails before any change when the API password, the JWT signing key or the websocket token is missing or too
   short. The message names the vault variables and never shows the values.
3. As the operator:
   - creates `~/.freqtrade` and `~/.freqtrade/user_data` (0700);
   - installs the deploy key `~/.freqtrade/deploy_key` (0600) when `freqtrade_alif_deploy_key` is not empty;
   - checks out `freqtrade_alif_repo` at `freqtrade_alif_version` in `~/.freqtrade/alif`, discarding local edits;
   - renders `~/.freqtrade/user_data/config.secrets.json` (0600): dry run, trade database, Hyperliquid API wallet,
     Telegram, API server;
   - pulls `docker.io/freqtradeorg/freqtrade@<freqtrade_image_digest>` when it is missing;
   - installs `~/.config/containers/systemd/freqtrade.container`: the checkout mounted read-only at `/alif`, the
     writable `user_data`, the API on `127.0.0.1:<freqtrade_api_port>`, `UserNS=keep-id:uid=1000,gid=1000` so the
     bot writes its files as the operator, health check on `/api/v1/ping`;
   - restarts the unit when the checkout, the secrets or the quadlet changed, starts it and waits for the API.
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
  and the trade database in `~/.freqtrade/user_data` lets the bot resume its open trades.

## Requirements

- `playbooks/install_base.yml` ran on the host, with `freqtrade_ui_port` (8443 by default) in
  `podman_monitoring_caddy_extra_ports`.
- Vault variables: `vault_freqtrade_alif_deploy_key`, `vault_freqtrade_hyperliquid_wallet_address`,
  `vault_freqtrade_hyperliquid_private_key`, `vault_freqtrade_telegram_token`, `vault_freqtrade_telegram_chat_id`,
  `vault_freqtrade_api_password`, `vault_freqtrade_api_jwt_secret_key`, `vault_freqtrade_api_ws_token`.

## Variables

<!-- BEGIN VARIABLES -->
| Variable | Type | Default | Required | Description |
| --- | --- | --- | --- | --- |
| `freqtrade_version` | str | pinned in `defaults/main.yml` | no | Freqtrade release, documentation only. The image is pulled by `freqtrade_image_digest`. |
| `freqtrade_image_digest` | str | `sha256:4792be91fdcd98dc68072ea11fd34f5ae6ba56d002db7a6eef...` (truncated, see `defaults/main.yml`) | no | Digest of `docker.io/freqtradeorg/freqtrade:<freqtrade_version>` the quadlet runs. |
| `freqtrade_alif_repo` | str | `git@github.com:nayrosk/alif.git` | no | Git repository holding `user_data/strategies/` and `user_data/config.json`. |
| `freqtrade_alif_version` | str | pinned in `defaults/main.yml` | yes | Commit of `freqtrade_alif_repo` deployed on the host. Use a full SHA. A change restarts the bot. |
| `freqtrade_alif_deploy_key` | str | secret | yes | Read-only deploy key of `freqtrade_alif_repo`, OpenSSH private key. Empty for a repository that needs no key. The role default aliases the vault variable `vault_freqtrade_alif_deploy_key`. |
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
