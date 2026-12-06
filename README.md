# mini-wallet

Учебный микросервисный backend электронного кошелька: регистрация, пополнение, переводы и история операций

**Стек:** Java 21 · Spring Boot 4.1 · Spring Security / JWT · PostgreSQL · Flyway · Kafka · Spring Cloud Gateway · nginx · OpenAPI · Docker Compose.

## Возможности

- Регистрация и вход по JWT; доступ к кошелькам, платежам и выпискам своего пользователя.
- Пополнение и переводы в RUB с двойной записью и блокировками кошельков.
- Идемпотентность платежей и денежных операций при повторных запросах.
- Transactional outbox и отдельная модель выписки, обновляемая через Kafka.

## Архитектура

```mermaid
flowchart LR
    Client[Клиент / Swagger UI] --> Nginx["nginx :8080"]
    Nginx --> Gateway[API Gateway]
    Gateway --> User["user — пользователи и JWT"]
    Gateway --> Payment["payment — платёжные поручения"]
    Gateway --> Ledger["ledger — кошельки и проводки"]
    Gateway --> Statement["statement — выписки"]
    Payment -->|REST + JWT| Ledger
    Ledger -->|Outbox| Kafka
    Kafka --> Statement
```

Четыре бизнес-сервиса и gateway — отдельные приложения. В локальном окружении используется один PostgreSQL с отдельной схемой для каждого бизнес-сервиса. Команды выполняются по REST, выписка обновляется асинхронно.

## Быстрый запуск через Compose

Нужен Docker с Compose и Linux containers. Порты `8080`, `5432` и `9092` должны быть свободны. Java и Maven на компьютере не требуются.

Из корня проекта:

```shell
docker compose up --build -d --wait --wait-timeout 300
docker compose ps -a
```

Откройте **[Swagger UI](http://localhost:8080/swagger-ui.html)**. Первый запуск собирает образы, создаёт PostgreSQL и Kafka и применяет миграции Flyway. Контейнер `jwt-init` создаёт пару RSA-ключей в Docker volumes, `kafka-init` создаёт топик `ledger-transactions`. Оба завершаются со статусом `Exited (0)`.

Для остановки используйте `docker compose down`. Данные и JWT-ключи сохраняются в Docker volumes.

С Python 3.10 или новее можно повторить проверку через API. Она создаёт отдельного пользователя и два кошелька, проверяет перевод, повтор того же запроса, балансы, обе записи выписки и HTTP-ответы на запрос без токена и внутренний маршрут.

```shell
python scripts/smoke_wallet.py --base-url http://127.0.0.1:8080
```

## Демонстрация через Swagger

1. **User:** выполните register и login. Скопируйте `accessToken` в **Authorize** без слова `Bearer`.
2. **Ledger:** создайте два кошелька с валютой `RUB`, сохраните их `id` как A и B.
3. **Payment:** выберите пример «Пополнение» и внесите `100.00` на A. Затем по примеру «Перевод» отправьте `25.00` с A на B. Для каждого нового платежа задайте свой `Idempotency-Key`.
4. **Ledger / Statement:** проверьте балансы A = `75.00`, B = `25.00` и выписки по их `walletId`. Записи выписки могут появиться с небольшой задержкой.
5. Повторите перевод с тем же телом и ключом: вернётся прежний платёж, балансы останутся прежними.

## CI и выпуск образов

- CI проверяет дерево и коммиты PR через Gitleaks и собирает отчёт Semgrep. Матрица запускает Maven-тесты пяти модулей, собирает финальные образы, проверяет отсутствие JWT-файлов и сохраняет результаты Trivy и CycloneDX SBOM. [Workflow CI](.github/workflows/ci.yml)
- Итоговая проверка `mini-wallet-ci` требует успешного завершения всех обязательных заданий. Trivy блокирует находки `CRITICAL` с доступным исправлением. В отчёте остаются уязвимости других уровней и находки без исправлений.
- Выпуск запускается вручную с `main`. Workflow публикует уже просканированные образы в GHCR и сохраняет `release-images.json` с привязкой к git SHA, платформе, SBOM и digest. Следующее задание разворачивает эти digest в чистом kind и запускает smoke-тест. [Workflow выпуска](.github/workflows/release.yml)

## Запуск Helm и kind с нуля

Для Windows нужны Docker Desktop с Linux containers, Git for Windows и PowerShell. Установщик скачивает Helm, kind и kubectl в `.local/bin` проекта и проверяет SHA-256. Для smoke-теста нужен Python 3. Все команды выполняются из корня репозитория.

```powershell
& .\scripts\install-kind-tools.ps1
$env:PATH = "$PWD\.local\bin;$env:PATH"
$env:KUBECONFIG = "$PWD\.local\kubeconfig"
$gitBash = "$env:ProgramFiles\Git\bin\bash.exe"
helm lint deploy/helm/mini-wallet -f deploy/helm/mini-wallet/values-kind.yaml --strict
kind create cluster --name mini-wallet --wait 120s
& $gitBash scripts/kind-images.sh
& $gitBash scripts/deploy-kind.sh
```

Для Linux x86_64 установите те же версии командой `bash scripts/ci/install-kind-tools.sh`. Добавьте `$PWD/.local/bin` в `PATH`, задайте `KUBECONFIG="$PWD/.local/kubeconfig"` и вызовите те же скрипты через `bash`. [Команды для Windows и Linux](docs/operations.md#локальный-стенд-kind)

В отдельном терминале с тем же `KUBECONFIG` откройте gateway на локальном порту 18080. Пока работает port-forward, запустите smoke во втором терминале.

```shell
kubectl --context kind-mini-wallet -n mini-wallet port-forward service/gateway-service 18080:8085
```

```shell
python scripts/smoke_wallet.py --base-url http://127.0.0.1:18080
```

Скрипт развёртывания подготавливает PostgreSQL и Kafka с PVC, создаёт топик, сохраняет пароль и JWT-ключ в namespace и ждёт готовности пяти приложений. [Helm chart](deploy/helm/mini-wallet)

## Мониторинг и эксплуатация

После запуска kind выполните `bash scripts/deploy-monitoring.sh` из Git Bash или Bash в Linux. Grafana показывает доступность сервисов, частоту HTTP-запросов, 5xx и p95 для gateway и payment. Команды для port-forward, диагностики, демонстрации алерта и отката приведены в инструкции. [Инструкция эксплуатации](docs/operations.md)

## Подробнее

- [HTTP API и авторизация](docs/api.md)
- [Docker, локальная разработка и тесты](docs/docker.md)
- [Ротация JWT, GHCR, Kubernetes, мониторинг и восстановление](docs/operations.md)
- [Архитектурные решения и границы реализации](docs/PROJECT.md)
