# Проверка кластера

Начните с `make run && make setup` на чистом кластере. Для SQL используется
`scripts/ch.sh`: он подключается к первой реплике, а `CH_NODE` позволяет
выбрать другой узел.

## Маршрутизация, корректировка и API

В этих пробах используется отдельная дата за пределами симуляции. Запускайте
их до полного прогона продюсера и очистите кластер перед ним.

```sh
publish_reading() {
    printf '%s\n' "{\"realty_id\":1,\"user_id\":1,\"tariff_id\":1,\"gauge_id\":1,\"reading_date\":\"2022-01-01\",\"day_kw\":$1,\"night_kw\":20,\"created_at\":\"2022-01-01 $2:00:00\"}" |
        docker compose --env-file .env.local exec -T energosbyt_kafka \
            kafka-console-producer --bootstrap-server localhost:9092 --topic gauges_shard1
}

publish_reading 100 20

./scripts/ch.sh --query "
    SELECT hostName() AS host, count() AS rows
    FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
    WHERE realty_id = 1 AND reading_date = '2022-01-01'
    GROUP BY host ORDER BY host
"
```

После обработки сообщения запрос возвращает по одной строке на `ch1` и
`ch2`. На остальных узлах этой записи нет.

```sh
publish_reading 125 21
./scripts/ch.sh --query "
    SELECT reading_date, day_kw
    FROM energosbyt.fact_meter_readings_dist
    WHERE realty_id = 1 AND reading_date = '2022-01-01'
    SETTINGS final = 1
"
curl -fsS 'http://localhost:8080/realty/1/readings?date_from=2022-01-01&date_to=2022-01-01'
```

После обработки корректировки SQL и API показывают одно актуальное чтение
с `day_kw = 125`, у API `count = 1`.

## Отказ второй реплики

```sh
docker compose --env-file .env.local stop energosbyt_ch2
publish_reading 150 22
./scripts/ch.sh --query "
    SELECT day_kw FROM energosbyt.fact_meter_readings FINAL
    WHERE realty_id = 1 AND reading_date = '2022-01-01'
"
docker compose --env-file .env.local start energosbyt_ch2
CH_NODE=energosbyt_ch2 ./scripts/ch.sh --query 'SYSTEM SYNC REPLICA energosbyt.fact_meter_readings'
CH_NODE=energosbyt_ch2 ./scripts/ch.sh --query "
    SELECT day_kw FROM energosbyt.fact_meter_readings FINAL
    WHERE realty_id = 1 AND reading_date = '2022-01-01'
"
```

Первая реплика принимает исправление при остановленной второй. После
синхронизации обе показывают `150`.

## Полный поток

Выполните `make teardown && make setup && make streamer-start`. После
окончания публикации проверьте отставание всех шести групп:

```sh
docker compose --env-file .env.local exec -T energosbyt_kafka \
    kafka-consumer-groups --bootstrap-server localhost:9092 --all-groups --describe
```

Когда отставание равно нулю, проверьте реплики, длительность периода и платежи:

```sh
./scripts/ch.sh --multiquery <<'SQL'
SELECT hostName() AS host, uniqExact(realty_id, reading_date) AS daily_readings
FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
GROUP BY host ORDER BY host;

SELECT uniqExact(toStartOfMonth(reading_date)) AS months, count() AS readings
FROM energosbyt.fact_meter_readings_dist SETTINGS final = 1;

SELECT
    (SELECT sum(price) FROM energosbyt.fact_payments_dist) AS paid,
    (SELECT sum(price) FROM energosbyt.fact_invoice_dist) AS charged;
SQL

curl -fsS 'http://localhost:8080/realty/1/payments?limit=2&offset=0'
```

Счётчики совпадают попарно (`ch1` и `ch2`, `ch3` и `ch4`, `ch5` и
`ch6`). Потребление показывает 36 месяцев и 1 096 000 актуальных показаний.
Оплаченная сумма больше нуля и меньше начисленной. Панель собираемости
относит платежи к месяцу счёта, сопоставляя их по объекту и сроку оплаты.
В API `count` относится ко всем платежам объекта, а `payments` содержит до
двух самых свежих строк.
