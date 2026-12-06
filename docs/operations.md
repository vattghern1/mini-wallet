# Эксплуатация mini-wallet

Все команды выполняются из корня репозитория. Примеры используют Docker с Linux containers и одноузловой кластер `kind-mini-wallet`. Для скриптов проверки понадобится Python 3.10 или новее со стандартной библиотекой. На Windows команды Bash выполняются в Git Bash или через `& $gitBash scripts/имя.sh` из PowerShell.

## Compose и ротация JWT

```bash
docker compose up --build -d --wait --wait-timeout 300
docker compose ps -a
docker compose logs jwt-init kafka-init
python scripts/smoke_wallet.py --base-url http://127.0.0.1:8080
```

Для параллельного запуска задайте отдельный проект и свободные порты. Он получит свои volumes и сеть. Kafka объявит клиентам внешний порт из `WALLET_KAFKA_PORT`.

```powershell
$env:WALLET_POSTGRES_PORT = '15432'
$env:WALLET_KAFKA_PORT = '19092'
$env:WALLET_HTTP_PORT = '18080'
docker compose -p mini-wallet-devsec-check up --build -d --wait --wait-timeout 300
python scripts/smoke_wallet.py --base-url http://127.0.0.1:18080
docker compose -p mini-wallet-devsec-check down
```

Старый приватный JWT-ключ присутствует в истории Git. Обновите любое окружение, в котором он использовался, чтобы сервисы проверяли подписи только новой парой. Токены старой пары перестанут действовать, пользователи снова входят в систему. При первом запуске после обновления Compose сам генерирует свою пару. Чтобы явно сменить существующую пару, остановите Java-приложения и поднимите их после генерации.

```bash
docker compose stop nginx gateway-service user-service payment-service ledger-service statement-service
docker compose run --rm --no-deps jwt-init --rotate
docker compose up -d --wait --wait-timeout 300
docker compose exec -T user-service stat -c '%u:%g %a' /keys/private/jwt-private.pem
docker compose exec -T payment-service sh -c 'test ! -e /keys/private/jwt-private.pem'
```

Ожидаемые права приватного файла в Compose — `10001:10001 400`. Docker монтирует том приватного ключа для чтения в `user-service`. Публичный ключ подключён к четырём приложениям, которые проверяют JWT. `docker compose down` сохраняет тома. Флаг `--volumes` удаляет данные PostgreSQL, Kafka и пару ключей.

Для IDE подготовьте отдельную пару командой `bash scripts/prepare-jwt.sh`. Повторный запуск проверяет и сохраняет пару из `.local/jwt`. Явная замена выполняется через `bash scripts/prepare-jwt.sh --rotate`. Храните каталог в рабочей папке с доступом только для своей учётной записи. Папка `.local` исключена из Git и Docker-контекста. [Запуск из IDE](docker.md#запуск-java-сервисов-из-ide)

Если этот checkout собирался до переноса ключей, выполните `mvnw clean` в затронутых модулях перед ручной упаковкой JAR. Это удалит старые копии ресурсов из `target`. Docker собирает JAR в отдельном каталоге с исходниками текущей версии.

## Проверки Maven и CI

Локальным Maven-тестам нужен JDK 21. Gateway работает без инфраструктуры. Для четырёх остальных модулей запустите PostgreSQL, а для ledger и statement также Kafka с топиком. Команды ниже выполняются в Bash из корня проекта.

```bash
docker compose up -d --wait postgres kafka
docker compose run --rm --no-deps kafka-init
for module in gateway-service user_service payment-service ledger-service statement_service; do
  bash scripts/test-module.sh "$module" || break
done
```

Каждому модулю скрипт передаёт отдельную временную RSA-пару или публичную часть. Временный каталог удаляется при выходе. У Maven остаётся обычный путь запуска `test`, отчёты лежат в `<модуль>/target/surefire-reports`. Чтобы проверить другой стенд, задайте `SPRING_DATASOURCE_URL` с нужной схемой модуля и для Kafka задайте `SPRING_KAFKA_BOOTSTRAPSERVERS`. У Kafka на хосте по умолчанию порт 9092, в Docker-сети адрес `kafka:9092`.

```bash
bash scripts/ci/scan-secrets.sh --worktree
bash scripts/ci/scan-secrets.sh --history
python3 scripts/ci/test-trivy-policy.py
```

Проверка истории ожидаемо обнаруживает старую находку и завершится ошибкой. Для PR сканируются собранное дерево и диапазон коммитов PR, вывод Gitleaks очищается и его файлы не выгружаются как артефакты. Semgrep CE запускает версионируемые Java-правила и публикует JSON. Ошибка запуска сканера останавливает проверку. Находки Semgrep идут в отчёт для разбора. Trivy сохраняет полный отчёт и отдельно CycloneDX SBOM. При проверке первого образа порог `CRITICAL` заблокировал Spring MVC 7.0.8 и Tomcat 11.0.22. Патч Spring Boot 4.1.3 обновил обе управляемые зависимости во всех модулях. Для будущих находок сначала проверьте доступное обновление. Обоснованное исключение должно называть CVE, компонент, причину и срок пересмотра. [Версии зависимостей Spring Boot 4.1](https://docs.spring.io/spring-boot/4.1/appendix/dependency-versions/coordinates.html)

В контрольном локальном прогоне после обновления Trivy не нашёл блокирующих CVE ни в одном из пяти образов. Для следующего выпуска результат определяет новый прогон с актуальной базой Trivy.

На PR проверка `mini-wallet-ci` объединяет проверки исходников, пяти образов и конфигурации. После первого успешного PR владелец может сделать этот статус обязательным для `main` в GitHub Rulesets или Branch protection. Проверьте фактический статус на PR после включения правила. Артефакты отдельных образов называются `checks-<service>`. [CI workflow](../.github/workflows/ci.yml)

## Локальный стенд kind

На Windows x86_64 используйте PowerShell.

```powershell
& .\scripts\install-kind-tools.ps1
$env:Path = "$PWD\.local\bin;$env:Path"
$env:KUBECONFIG = "$PWD\.local\kubeconfig"
$gitBash = "$env:ProgramFiles\Git\bin\bash.exe"
helm version --short
kind version
kubectl version --client
kind create cluster --name mini-wallet --wait 120s
& $gitBash scripts/kind-images.sh
& $gitBash scripts/deploy-kind.sh
```

На Linux x86_64 установите те же версии и запустите стенд.

```bash
bash scripts/ci/install-kind-tools.sh
export PATH="$PWD/.local/bin:$PATH"
export KUBECONFIG="$PWD/.local/kubeconfig"
kind create cluster --name mini-wallet --wait 120s
bash scripts/kind-images.sh
bash scripts/deploy-kind.sh
```

В новых терминалах снова задайте `PATH` и `KUBECONFIG`. Если `kind get clusters` уже показывает `mini-wallet`, используйте существующий кластер. Для повторной установки в него выполните `scripts/deploy-kind.sh`. При изменении кода можно собрать образы с новым тегом через `bash scripts/kind-images.sh dev2` и передать `--set-string image.tag=dev2` скрипту развёртывания. Helm использует отдельный Deployment и Service на приложение. PVC PostgreSQL и Kafka создаются отдельно от Helm-релиза. Ledger работает в одном экземпляре. Проверки liveness смотрят на процесс приложения, readiness для приложений с PostgreSQL учитывает доступность базы. Kafka готовится и проверяется отдельным Job.

```bash
helm lint deploy/helm/mini-wallet -f deploy/helm/mini-wallet/values-kind.yaml --strict
helm template mini-wallet deploy/helm/mini-wallet -f deploy/helm/mini-wallet/values-kind.yaml
kubectl --context kind-mini-wallet -n mini-wallet get pods,svc,pvc,jobs
kubectl --context kind-mini-wallet -n mini-wallet port-forward service/gateway-service 18080:8085
```

В другом терминале выполните `python scripts/smoke_wallet.py --base-url http://127.0.0.1:18080`. Smoke можно повторять. Он использует свежих пользователей, кошельки и ключи идемпотентности. Если параллельный Compose уже занял 18080, укажите, например, `18081:8085` в port-forward и `--base-url http://127.0.0.1:18081` в Python-скриптах.

Ключи и пароль kube-стенда создаются перед установкой в namespace `mini-wallet`. Повторное развёртывание использует их снова. Приватный ключ находится в отдельном Secret и читается приложением от UID/GID `10001`. Публичный ключ находится в ConfigMap. Для установки со своими секретами создайте перед запуском `mini-wallet-db` с ключами `username`, `password`, `mini-wallet-jwt-private` с файлом `jwt-private.pem` и `mini-wallet-jwt-public` с файлом `jwt-public.pem`. При смене пары на существующем стенде обновите оба объекта в окно обслуживания и перезапустите четыре потребителя ключей. Пароль живого PostgreSQL меняется в самой базе, после чего обновляется Kubernetes Secret.

## Выпуск и установка из GHCR

1. После прохождения CI и попадания release workflow в `main` откройте GitHub Actions → **Publish and smoke-test mini-wallet** → **Run workflow**. Выберите `main`.
2. Скачайте `release-images` и артефакты `checks-<service>`. В `release-images.json` проверьте `gitSha`, `runId`, платформу и ссылки по digest. Успешный job **Verify the GHCR release in kind** подтверждает развёртывание именно этих ссылок. Скачиваемый `release-smoke` содержит результат API-проверки. При падении smoke опубликованные образы считаются непроверенным выпуском. [Release workflow](../.github/workflows/release.yml)
3. Для своего кластера проверьте доступ к пакетам. Публичные пакеты проверяются обычным `docker pull` по digest без авторизации. Для закрытых пакетов используйте отдельный `imagePullSecret` со чтением пакетов. В CI разрешите Actions этого репозитория читать опубликованные пакеты. [Доступ к GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

```bash
mkdir -p .local
python3 scripts/release-values.py release-images.json > .local/release-values.json
bash scripts/deploy-kind.sh -f .local/release-values.json
```

Для закрытых образов заранее создайте секрет в `mini-wallet`. Токен должен иметь права чтения соответствующих пакетов.

```bash
kubectl --context kind-mini-wallet create namespace mini-wallet --dry-run=client -o yaml \
  | kubectl --context kind-mini-wallet apply -f -
read -r -p 'GitHub login: ' ghcr_user
read -r -s -p 'GHCR read token: ' ghcr_token
printf '\n'
kubectl --context kind-mini-wallet -n mini-wallet create secret docker-registry ghcr-pull \
  --docker-server=ghcr.io --docker-username="$ghcr_user" --docker-password="$ghcr_token"
unset ghcr_token
bash scripts/deploy-kind.sh -f .local/release-values.json --set-string image.pullSecret=ghcr-pull
```

Все пять ссылок из манифеста устанавливаются по digest. Откройте gateway через port-forward и повторите smoke.

## Метрики и восстановление выписки

```bash
bash scripts/deploy-monitoring.sh
```

Оставьте эти команды запущенными в отдельных терминалах с настроенным kubeconfig.

```bash
kubectl --context kind-mini-wallet -n mini-wallet port-forward service/gateway-service 18080:8085
kubectl --context kind-mini-wallet -n mini-wallet port-forward service/prometheus 19090:9090
kubectl --context kind-mini-wallet -n mini-wallet port-forward service/grafana 13000:3000
```

В Grafana откройте дашборд Mini Wallet. Prometheus получает метрики с внутренних портов приложений. Порт gateway для API сохраняет отдельные пробы `/livez` и `/readyz`. Запустите smoke и дождитесь нескольких сборов метрик, чтобы увидеть графики частоты и p95. Метрики хранятся во временном томе до пересоздания Pod Prometheus. [Дашборд Mini Wallet](http://127.0.0.1:13000/d/mini-wallet)

```bash
python scripts/verify_recovery.py
```

Сценарий проверяет доступность пяти целей, наличие bucket-серий gateway и payment и отсутствие метрик на публичном порту gateway. Затем он временно масштабирует `statement-service` до нуля, делает перевод и фиксирует фактический HTTP-ответ выписки. Алерт `StatementServiceUnavailable` переходит в `firing` после двух минут недоступности. Скрипт восстанавливает число реплик, измеряет время до появления обеих записей и ждёт разрешения алерта. Последний повтор перевода подтверждает отсутствие повторного списания в этом сценарии. Выписка обновляется асинхронно.

В контрольном прогоне gateway вернул для выписки HTTP 500, пока сервис был выключен. Перевод прошёл, обе записи появились через 16 секунд после запуска сервиса, алерт вернулся в `resolved`. Это измерение для одного прогона на локальном kind.

## Откат payment-service

Перед проверкой разверните базовый релиз, откройте port-forward gateway и возьмите второй проверенный образ `payment-service` из `release-images.json`. Обе версии должны поддерживать текущую схему PostgreSQL.

```bash
python scripts/verify_rollback.py --next-image 'ghcr.io/OWNER/mini-wallet-payment-service@sha256:DIGEST'
```

Для репетиции без GHCR соберите второй образ с тегом `mini-wallet/payment-service:rollback-demo` и отдельной меткой, затем загрузите его в kind. Это проверяет переход между разными локальными образами с той же схемой БД.

```bash
docker build --provenance=false --label org.mini-wallet.demo=rollback \
  -f dockerfiles/payment-service.Dockerfile -t mini-wallet/payment-service:rollback-demo .
kind load docker-image --name mini-wallet mini-wallet/payment-service:rollback-demo
python scripts/verify_rollback.py --next-image mini-wallet/payment-service:rollback-demo
```

Скрипт сохраняет номер исходной ревизии и фактический image ID Pod, обновляет только payment, выполняет smoke и вызывает `helm rollback`. Финальный smoke выполняется после подтверждения возвращённого образа. Helm откатывает конфигурацию и образы Kubernetes. Миграции Flyway остаются применёнными.

Контрольный локальный прогон перевёл payment с образа на Spring Boot 4.1.0 на образ с 4.1.3 и восстановил исходный runtime image ID. Smoke прошёл до обновления, после него и после отката.

| Образ в kind | Runtime image ID |
| --- | --- |
| Исходный и восстановленный `mini-wallet/payment-service:dev` | `sha256:cdf58570e48e4b1d66273cdf0702e4bfb73eeb25c14ec552bc84e3428af31939` |
| Кандидат `mini-wallet/payment-service:rollback-demo` | `sha256:9714427be0b941ac2a43345256d9336265f12ce39013c474d1008a89421f574c` |

## Диагностика

```bash
kubectl --context kind-mini-wallet -n mini-wallet get pods,svc,pvc,jobs
kubectl --context kind-mini-wallet -n mini-wallet get events --sort-by=.lastTimestamp
kubectl --context kind-mini-wallet -n mini-wallet logs statefulset/kafka --tail=80
kubectl --context kind-mini-wallet -n mini-wallet logs job/kafka-init
kubectl --context kind-mini-wallet -n mini-wallet logs deployment/payment-service --tail=80
kubectl --context kind-mini-wallet -n mini-wallet exec deployment/user-service -- stat -c '%u:%g %a' /keys/private/jwt-private.pem
helm --kube-context kind-mini-wallet -n mini-wallet history mini-wallet
```

- `ImagePullBackOff` требует проверить точный digest и доступ токена к GHCR. Для локального тега проверьте, что `kind load docker-image` загружал образ в этот кластер.
- Если Job Kafka не завершился, проверьте готовность брокера и лог Job. Проверяющие приложения получают адрес `kafka:9092` из chart.
- Если перевод успешен, а выписка ещё пуста, проверьте consumer statement и наличие топика `ledger-transactions`. Убедитесь, что после запуска consumer видны обе записи операции.
- Для освобождения ресурсов завершите port-forward и выполните `kind delete cluster --name mini-wallet`. Команда удаляет демо-кластер и его локальные PVC.
