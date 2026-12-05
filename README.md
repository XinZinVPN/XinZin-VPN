<p align="center">
  <img src="pics/XINZINVPN.png" alt="XinZin VPN" width="600">
</p>

# XinZin VPN

## 🇷🇺 Русский (Ru)

### О проекте

**XinZin VPN** — это агрегированная VPN-подписка, объединяющая серверы из нескольких популярных открытых конфигураций:

1. `AetrisVPN`
2. `NosokVPN`
3. `Subzio`
4. `FlareFeed`
5. `IgareckVPN`
6. `Luxxuria`
7. `FreeVPN`
8. `FastNodes`

Подписка обновляется автоматически каждый час. Один цикл обновления занимает около 20–25 минут.

### Как это работает?

Для обеспечения качества и актуальности списка серверов используется несколько этапов сбора, фильтрации и проверки. Все проверки выполняются автоматически на серверах GitHub Actions.

**1. Сбор, нормализация и удаление дубликатов**

Серверы собираются из всех источников. Ссылки приводятся к единому виду, совместимому с клиентами: некорректные и неподдерживаемые параметры удаляются. Сохраняются только протоколы VLESS, Trojan, Shadowsocks, VMess, Hysteria2 и TUIC. HTTP и SOCKS не используются: они ненадёжны и плохо подходят для обхода блокировок в России.

Дубликаты определяются по паре «адрес + порт»: если один и тот же сервер встречается в нескольких источниках, остаётся первый вариант (порядок определяется приоритетом источников).

**2. TCP Ping**

Выполняется проверка TCP-соединения. Она позволяет предварительно оценить доступность серверов и отсеять неработающие или некорректные конфигурации. Серверы на UDP-протоколах (Hysteria2 и TUIC) таким способом проверить нельзя, поэтому они переходят к следующему этапу без этой проверки.

**3. Проверка конфигурации sing-box и Xray**

Каждый сервер преобразуется в конфигурацию sing-box и проверяется на корректность. Серверы с транспортом XHTTP sing-box не поддерживает, поэтому они преобразуются в конфигурацию Xray-core и проверяются им. Серверы, которые не может запустить ни один из движков (например, из-за некорректных параметров), исключаются. Дальнейшие проверки (URL Test, Speed Test, определение страны, проверка рекламы) для серверов XHTTP выполняет Xray, для остальных sing-box.

**4. URL Test**

Через каждый сервер с помощью локального прокси sing-box загружается страница `https://www.wikipedia.org/`. Сервер проходит проверку, если за отведённое время (5 секунд, с одной повторной попыткой) возвращает корректный ответ с реальным содержимым страницы. В ходе проверки также измеряется время отклика.

**5. Speed Test**

После URL Test выполняется проверка скорости загрузки через сервер с использованием Cloudflare Speed Test: через локальный прокси sing-box загружается 1 МБ данных. По результатам определяется скорость в Mbps (Мбит/с). Серверы, не прошедшие проверку или показавшие скорость ниже установленного минимума (1 Мбит/с), исключаются из итогового списка.

Это приблизительная оценка, а не точный замер скорости соединения.

**6. Определение местоположения**

Страна определяется по IP-адресу, с которого сервер выходит в интернет: через сервер запрашиваются до пяти сервисов геолокации (Cloudflare, ip-api.com, ipwho.is, ipinfo.io, ipapi.co), и результаты сопоставляются. Для серверов, работающих через CDN, флаг показывает страну выхода трафика, а не физическое расположение сервера.

Если определить местоположение не удаётся, вместо флага отображается 🇽🇽.

**7. Исключение серверов с выходом в России**

Серверы, у которых выходной IP-адрес находится в России, исключаются из списка.

**8. Проверка с российских узлов**

Доступность каждого сервера по TCP дополнительно проверяется с нескольких российских узлов сервиса check-host.net. Сервер исключается только в том случае, если он недоступен со всех ответивших узлов (ответить должны не менее двух). Результаты сохраняются на 12 часов.

Эта проверка не применяется к серверам на UDP-протоколах и к серверам из списков IgareckVPN и AetrisVPN, ориентированных на Россию. Если сервис проверки недоступен, этап пропускается и серверы не исключаются.

Перед проверкой с российских узлов применяется фильтр по диапазонам IP. В России зарубежный трафик к целым диапазонам IP ряда хостингов и CDN обрывается после первых ~16 КБ: соединение устанавливается, но данные перестают идти. Такие серверы проходят все проверки из облака, но не работают. Поэтому у каждого сервера определяется автономная система (ASN) через бесплатный DNS-сервис Team Cymru. Серверы из источников, которые их авторы проверяют из России (IgareckVPN, AetrisVPN), считаются подтверждёнными. Остальные серверы остаются, только если их подсеть /24 или их ASN (не менее двух подтверждённых серверов, значение настраивается) есть среди подтверждённых. Если определить ASN не удалось или подтверждённых серверов слишком мало, фильтр не применяется.

**9. Проверка рекламы и подмены трафика**

Через каждый сервер запрашиваются две служебные страницы по обычному HTTP с заранее известным содержимым (те, что используют браузеры для проверки интернета). Если ответ отличается или идёт перенаправление, сервер подменяет трафик (так обычно внедряют рекламу), и он помечается как небезопасный (🔓). Затем проверяется, открываются ли адреса рекламных сетей Google. Если открываются, сервер помечается как «с рекламой» (📢), если ни один не открывается при рабочем контрольном запросе, то как «реклама блокируется» (🚫). Если результат неоднозначный (например, из-за таймаутов), ставится ❔, чтобы у всех серверов в названии было одинаковое число значков. Это приблизительный признак: реклама внутри самих сервисов, например в видео YouTube, этой проверкой не определяется.

**10. Публикация**

Серверы переименовываются в формат «🇩🇪|🌩️|⌛|🔒|📢 XinZinVPN». Серверы сгруппированы по странам (по алфавиту кода страны), а внутри страны отсортированы: сначала лучшие по качеству, затем новые (🆕), затем безопасные (🔒), затем без рекламы, затем более быстрые. Пинг и сортировку по нему при желании выполняет сам клиент (например, Throne).

Значки в названии:

- 🇩🇪 флаг: страна выхода сервера (если страну определить не удалось, показывается другой значок вместо флага).
- Качество по скорости загрузки и отклику, измеренным при проверке, с поправкой на то, что сервер бесплатный: ☁️ обычный, 🌧️ неплохой, 🌩️ хороший, ⛈️ лучший.
- Возраст: 🆕 сервер в подписке меньше суток; ⌛ сутки и больше.
- Безопасность: 🔒 трафик защищён TLS или Reality; 🔓 шифрования TLS нет, отключена проверка сертификата или сервер подменяет содержимое страниц (клиенты вроде Throne помечают такие серверы как небезопасные).
- Реклама (последний значок): 📢 адреса рекламных сетей открываются; 🚫 они блокируются сервером. ❔ определить не удалось.

Ограничений на количество серверов нет: публикуются все серверы, прошедшие проверки, даже если их стало меньше, чем в прошлый раз. Если новый список оказался совсем пустым (например, все источники были недоступны), он не публикуется, и остаётся предыдущая версия.

В начало подписки добавляются служебные данные (название, ссылки и объявление со сводкой по количеству серверов и стран). Они отображаются в клиентах, которые поддерживают такую информацию, например в Throne.

**Кэш и лимит времени.** Определение страны и ASN сохраняется на 24 часа, а результат проверки рекламы на 12 часов (файл `cache/node_info.json`), поэтому каждый час заново проверяются в основном только новые серверы. Чтобы запуск гарантированно укладывался в лимит GitHub Actions (60 минут), проверка из российских узлов и проверка рекламы получают только то время, которое осталось от общего бюджета запуска (50 минут): если времени не хватает, проверка из России сокращается или пропускается, а у серверов без проверки рекламы ставится ❔. Подписка публикуется в любом случае. Транспорт XHTTP публикуется только для серверов VLESS, потому что для остальных протоколов клиенты (например, Throne) его не поддерживают.

### Как пользоваться подпиской?

XinZin VPN — это стандартная подписка в виде списка ссылок (`vless://`, `vmess://`, `ss://` и т. д.), поддерживаемая клиентами, которые умеют импортировать подписки по URL, включая Throne, NekoBox и HAPP. Работа в Throne проверена, в остальных клиентах подписка должна импортироваться так же, но проверена не везде.

**Общая инструкция по добавлению подписки:**

1. Скопируйте URL-адрес подписки XinZin VPN.
2. Откройте используемый VPN-клиент.
3. Найдите раздел управления профилями или подписками.
4. Выберите добавление подписки по URL (Import from URL / Add Subscription).
5. Вставьте скопированную ссылку и сохраните её.
6. Запустите обновление подписки, чтобы загрузить список серверов.
7. Выберите подходящий сервер и подключитесь к нему.

**NekoBox:**
- Откройте приложение.
- Перейдите в раздел конфигураций.
- Нажмите `+` и выберите импорт из URL.
- Вставьте ссылку на подписку и подтвердите добавление.
- Обновите конфигурацию и выберите сервер.

**Throne / HAPP:**
- Откройте приложение.
- Найдите раздел профилей или подписок.
- Добавьте новую подписку через URL.
- Вставьте ссылку и сохраните профиль.
- Обновите список серверов и подключитесь к выбранному.

*Названия пунктов меню могут отличаться в зависимости от версии приложения.*

### Важная информация о стабильности

XinZin VPN зависит от сторонних проектов и используемых ими источников серверов. Поэтому стабильная работа подписки и постоянная доступность всех серверов не гарантируются.

Серверы могут переставать работать, удаляться или изменяться без предварительного уведомления. Результаты TCP Ping, URL Test и Speed Test также не гарантируют дальнейшую работоспособность сервера или сохранение измеренной скорости.

Все проверки выполняются на серверах GitHub за пределами России, поэтому сервер, успешно прошедший проверки, может не работать у вас, например из-за блокировок со стороны провайдера. Проверка с российских узлов лишь частично снижает этот риск: она проверяет только доступность по TCP и не выявляет блокировку по содержимому трафика (DPI).

Определение географического местоположения серверов может быть неточным. Отображаемые флаги стран не всегда соответствуют фактическому расположению серверов.

### Примечания

P.S.

Проект находится в разработке.

Этот код был написан нейросетью, так как я не знаю Python и в целом не очень хорошо знаком с GitHub. Делаю эту подписку больше для себя, чем для остальных, но буду не против, если ей будут пользоваться другие.

### Ресурсы

**Исходные репозитории используемых подписок:**

- **IgareckVPN:** https://github.com/igareck/vpn-configs-for-russia
- **AetrisVPN:** https://github.com/flaafix/AetrisVPN
- **FlareFeed:** https://github.com/svinakraft-maker/FlareFeed
- **Subzio:** https://github.com/Subzio/subzio
- **NosokVPN:** https://github.com/aviamastersgh/vpn-free-russia
- **Luxxuria:** https://github.com/luxxuria/harvester
- **FreeVPN:** https://github.com/sakazxc1400-creator/free-vpn-sub
- **FastNodes:** https://github.com/rtwo2/FastNodes


## 🇬🇧 English (En)

# About the Project

**XinZin VPN** is an aggregated VPN subscription that combines servers from several popular public VPN configurations:

1. `AetrisVPN`
2. `NosokVPN`
3. `Subzio`
4. `FlareFeed`
5. `IgareckVPN`
6. `Luxxuria`
7. `FreeVPN`
8. `FastNodes`

The subscription is updated automatically every hour. One update cycle takes about 20–25 minutes.

### How does it work?

To maintain the quality and availability of the server list, several collection, filtering and testing stages are performed. All checks run automatically on GitHub Actions servers.

**1. Collection, normalization and duplicate removal**

Servers are collected from all sources. Links are normalized into a form that clients accept: invalid and unsupported parameters are removed. Only the VLESS, Trojan, Shadowsocks, VMess, Hysteria2 and TUIC protocols are kept. HTTP and SOCKS are not used: they are unreliable and poorly suited to bypassing blocks in Russia.

Duplicates are detected by the "address + port" pair: if the same server appears in several sources, the first variant is kept (the order is defined by source priority).

**2. TCP Ping**

A TCP connection test is performed to check basic server accessibility and filter out unavailable or incomplete configurations. Servers that use UDP-based protocols (Hysteria2 and TUIC) cannot be checked this way, so they move on to the next stage without this check.

**3. sing-box and Xray Configuration Check**

Each server is converted into a sing-box configuration and validated. sing-box does not support the XHTTP transport, so such servers are converted into an Xray-core configuration and validated by Xray instead. Servers that neither engine can run (for example, because of invalid parameters) are excluded. The later checks (URL Test, Speed Test, country detection, ads check) are run by Xray for XHTTP servers and by sing-box for the rest.

**4. URL Test**

Through each server, via a local sing-box proxy, the page `https://www.wikipedia.org/` is downloaded. A server passes if it returns a valid response with the real page content within the time limit (5 seconds, with one retry). The response time is also measured during the check.

**5. Speed Test**

After the URL Test, a download speed test is performed through each server using Cloudflare Speed Test: 1 MB of data is downloaded through a local sing-box proxy. The speed is measured in Mbps. Servers that fail the test or do not meet the minimum speed threshold (1 Mbps) are excluded from the final list.

This is an approximate estimate, not a precise measurement of connection speed.

**6. Geolocation**

The country is determined by the IP address from which the server reaches the internet: up to five geolocation services (Cloudflare, ip-api.com, ipwho.is, ipinfo.io, ipapi.co) are queried through the server, and their answers are compared. For servers running behind a CDN, the flag shows the country where the traffic exits, not the physical location of the server.

If the location cannot be determined, a 🇽🇽 icon is displayed instead.

**7. Removal of servers exiting in Russia**

Servers whose exit IP address is located in Russia are removed from the list.

**8. Check from Russian nodes**

TCP reachability of each server is additionally checked from several Russian nodes of the check-host.net service. A server is removed only if it is unreachable from all nodes that responded (at least two must respond). Results are cached for 12 hours.

This check is not applied to servers using UDP-based protocols or to servers from the Russia-oriented IgareckVPN and AetrisVPN lists. If the checking service is unavailable, the stage is skipped and no servers are removed.

Before the check from Russian nodes, a filter by IP ranges is applied. In Russia, foreign traffic to whole IP ranges of a number of hosting providers and CDNs is cut off after the first ~16 KB: the connection is established, but data stops flowing. Such servers pass every check from the cloud but do not work. So the autonomous system (ASN) of every server is determined through the free Team Cymru DNS service. Servers from sources that their authors verify from Russia (IgareckVPN, AetrisVPN) count as proven. Other servers are kept only if their /24 subnet or their ASN (at least two proven servers, configurable) appears among the proven ones. If the ASN cannot be determined or there are too few proven servers, the filter is not applied.

**9. Ads and traffic tampering check**

Two service pages with known content (the ones browsers use for connectivity checks) are requested over plain HTTP through every server. If the response differs or is redirected, the server modifies traffic (which is how ads are usually injected) and it is marked as insecure (🔓). Then the addresses of Google's ad networks are requested. If they open, the server is marked as "with ads" (📢); if none of them opens while the control request works, it is marked as "ads are blocked" (🚫). If the result is unclear (for example, because of timeouts), ❔ is shown so that every server name has the same number of icons. This is only an approximate indicator: ads inside the services themselves, such as YouTube video ads, are not detected by this check.

**10. Publishing**

Servers are renamed to the "🇩🇪|🌩️|⌛|🔒|📢 XinZinVPN" format. Servers are grouped by country (alphabetically by country code) and sorted within each country: best quality first, then new (🆕), then secure (🔒), then without ads, then faster ones. The client (for example, Throne) can still do its own ping sorting.

Icons in the name:

- 🇩🇪 flag: the country of the server's exit (if the country could not be determined, another icon is shown instead of a flag).
- Quality, based on the download speed and response time measured during the checks, judged as a free server: ☁️ basic, 🌧️ decent, 🌩️ good, ⛈️ best.
- Age: 🆕 the server has been in the subscription for less than a day; ⌛ a day or more.
- Security: 🔒 traffic is protected by TLS or Reality; 🔓 there is no TLS encryption, certificate verification is disabled, or the server modifies page content (clients such as Throne mark these servers as insecure).
- Ads (the last icon): 📢 ad network addresses open; 🚫 the server blocks them. ❔ it could not be determined.

There is no limit on the number of servers: every server that passes the checks is published, even if there are fewer than last time. If the new list turns out to be completely empty (for example, all sources were unreachable), it is not published and the previous version is kept.

Service information (title, links and an announcement with the number of servers and countries) is added at the top of the subscription. It is displayed by clients that support such information, for example Throne.

**Cache and time limit.** Country and ASN detection results are kept for 24 hours and the ads check result for 12 hours (file `cache/node_info.json`), so every hour mostly only new servers are checked again. To make sure a run fits into the GitHub Actions limit (60 minutes), the check from Russian nodes and the ads check get only the time left in the overall run budget (50 minutes): if time is short, the check from Russia is shortened or skipped, and servers without an ads check get ❔. The subscription is published in any case. The XHTTP transport is published only for VLESS servers, because clients (for example, Throne) do not support it for other protocols.

### How to use the subscription

XinZin VPN is a standard subscription in the form of a list of links (`vless://`, `vmess://`, `ss://`, etc.), supported by clients that can import subscriptions by URL, including Throne, NekoBox and HAPP. It has been tested in Throne; other clients should import it the same way, but this has not been verified everywhere.

**General setup instructions:**

1. Copy the XinZin VPN subscription URL.
2. Open your preferred VPN client.
3. Navigate to the profiles or subscription management section.
4. Select the option to import a subscription from a URL.
5. Paste the copied link and save it.
6. Update the subscription to download the server list.
7. Select a server and connect.

**NekoBox:**
- Open the application.
- Navigate to the configuration section.
- Tap `+` and select URL import.
- Paste the subscription URL and confirm.
- Update the configuration and select a server.

**Throne / HAPP:**
- Open the application.
- Navigate to profiles or subscriptions.
- Add a new subscription using its URL.
- Paste the link and save the profile.
- Update the server list and connect to your preferred server.

*Menu names and navigation may vary depending on the application version.*

### Important: Stability Notice

XinZin VPN depends on third-party projects and their server sources. Therefore, continuous subscription stability and the availability of all servers cannot be guaranteed.

Servers may stop working, be removed or change without prior notice. TCP Ping, URL Test and Speed Test results do not guarantee continued server availability or that the measured speed will remain unchanged.

All checks run on GitHub servers outside Russia, so a server that passes the checks may still not work for you, for example because of blocking by your ISP. The check from Russian nodes only partially reduces this risk: it verifies TCP reachability only and does not detect blocking based on traffic content (DPI).

Server geolocation may also be inaccurate. Displayed country flags may not always reflect the actual server location.

### Notes

P.S.

The project is still under development.

This code was written by an AI because I don't know Python and am generally not very familiar with GitHub. I'm making this subscription more for myself than for anyone else, but I don't mind if others use it.

### Resources

**Source repositories:**

- **IgareckVPN:** https://github.com/igareck/vpn-configs-for-russia
- **AetrisVPN:** https://github.com/flaafix/AetrisVPN
- **FlareFeed:** https://github.com/svinakraft-maker/FlareFeed
- **Subzio:** https://github.com/Subzio/subzio
- **NosokVPN:** https://github.com/aviamastersgh/vpn-free-russia
- **Luxxuria:** https://github.com/luxxuria/harvester
- **FreeVPN:** https://github.com/sakazxc1400-creator/free-vpn-sub
- **FastNodes:** https://github.com/rtwo2/FastNodes


## 🇮🇷 فارسی (Fa)

# درباره پروژه

**XinZin VPN** یک اشتراک تجمیعی VPN است که سرورهای چندین کانفیگ عمومی و محبوب را در یک مجموعه گردآوری می‌کند:

1. `AetrisVPN`
2. `NosokVPN`
3. `Subzio`
4. `FlareFeed`
5. `IgareckVPN`
6. `Luxxuria`
7. `FreeVPN`
8. `FastNodes`

این اشتراک به‌صورت خودکار هر ساعت به‌روزرسانی می‌شود. هر چرخه به‌روزرسانی حدود ۲۰ تا ۲۵ دقیقه طول می‌کشد.

### این پروژه چگونه کار می‌کند؟

برای حفظ کیفیت و به‌روز بودن فهرست سرورها، چند مرحله گردآوری، فیلتر و آزمایش انجام می‌شود. تمام بررسی‌ها به‌صورت خودکار روی سرورهای GitHub Actions اجرا می‌شوند.

**۱. گردآوری، یکسان‌سازی و حذف موارد تکراری**

سرورها از تمام منابع جمع‌آوری می‌شوند. لینک‌ها به شکلی سازگار با کلاینت‌ها تبدیل می‌شوند و پارامترهای نامعتبر یا پشتیبانی‌نشده حذف می‌شوند. فقط پروتکل‌های VLESS، Trojan، Shadowsocks، VMess، Hysteria2 و TUIC نگه داشته می‌شوند. از HTTP و SOCKS استفاده نمی‌شود، چون قابل اعتماد نیستند و برای دور زدن محدودیت‌ها در روسیه مناسب نیستند.

موارد تکراری بر اساس جفت «آدرس + پورت» شناسایی می‌شوند: اگر یک سرور در چند منبع وجود داشته باشد، نخستین نسخه نگه داشته می‌شود (ترتیب بر اساس اولویت منابع تعیین می‌شود).

**۲. TCP Ping**

اتصال TCP بررسی می‌شود تا دسترسی اولیه به سرورها ارزیابی و کانفیگ‌های غیرفعال یا ناقص حذف شوند. سرورهای مبتنی بر پروتکل‌های UDP (یعنی Hysteria2 و TUIC) را نمی‌توان به این روش بررسی کرد، بنابراین بدون این بررسی به مرحله بعد می‌روند.

**۳. بررسی پیکربندی sing-box**

هر سرور به پیکربندی sing-box تبدیل و از نظر صحت بررسی می‌شود. سرورهایی که sing-box نمی‌تواند اجرا کند (مثلاً به‌دلیل ترنسپورت پشتیبانی‌نشده یا پارامترهای نامعتبر) حذف می‌شوند.

**۴. URL Test**

از طریق هر سرور و با استفاده از یک پروکسی محلی sing-box، صفحه `https://www.wikipedia.org/` دانلود می‌شود. سرور در صورتی قبول می‌شود که در زمان تعیین‌شده (۵ ثانیه، با یک تلاش مجدد) پاسخ درستی با محتوای واقعی صفحه برگرداند. زمان پاسخ‌گویی نیز در این مرحله اندازه‌گیری می‌شود.

**۵. Speed Test**

پس از URL Test، سرعت دانلود از طریق هر سرور با استفاده از Cloudflare Speed Test بررسی می‌شود: یک مگابایت داده از طریق پروکسی محلی sing-box دانلود می‌شود. سرعت بر حسب Mbps اندازه‌گیری می‌شود. سرورهایی که در آزمایش ناموفق باشند یا سرعت آن‌ها کمتر از حداقل مقدار تعیین‌شده (۱ Mbps) باشد، از فهرست نهایی حذف می‌شوند.

این مقدار فقط یک برآورد تقریبی است و اندازه‌گیری دقیق سرعت اتصال نیست.

**۶. تشخیص موقعیت جغرافیایی**

کشور بر اساس آدرس IP‌ای تعیین می‌شود که سرور با آن به اینترنت وصل می‌شود: از طریق سرور، حداکثر پنج سرویس موقعیت‌یابی (Cloudflare، ip-api.com، ipwho.is، ipinfo.io و ipapi.co) پرسیده شده و پاسخ‌ها با هم مقایسه می‌شوند. برای سرورهایی که پشت CDN کار می‌کنند، پرچم کشوری را نشان می‌دهد که ترافیک از آن خارج می‌شود، نه موقعیت فیزیکی سرور.

اگر موقعیت سرور قابل تشخیص نباشد، به‌جای پرچم از نماد 🇽🇽 استفاده می‌شود.

**۷. حذف سرورهای دارای خروجی در روسیه**

سرورهایی که آدرس IP خروجی آن‌ها در روسیه است از فهرست حذف می‌شوند.

**۸. بررسی از گره‌های روسیه**

دسترسی TCP هر سرور علاوه بر این از چند گره روسیه‌ای سرویس check-host.net نیز بررسی می‌شود. سرور فقط زمانی حذف می‌شود که از همه گره‌های پاسخ‌دهنده در دسترس نباشد (دست‌کم دو گره باید پاسخ دهند). نتایج به مدت ۱۲ ساعت ذخیره می‌شوند.

این بررسی روی سرورهای مبتنی بر پروتکل‌های UDP و سرورهای فهرست‌های IgareckVPN و AetrisVPN که برای روسیه تهیه شده‌اند اعمال نمی‌شود. اگر سرویس بررسی در دسترس نباشد، این مرحله رد می‌شود و هیچ سروری حذف نمی‌شود.

پیش از بررسی از گره‌های روسیه، فیلتری بر اساس محدوده‌های IP اعمال می‌شود. در روسیه ترافیک خارجی به کل محدوده‌های IP برخی هاستینگ‌ها و CDNها پس از حدود ۱۶ کیلوبایت اول قطع می‌شود: اتصال برقرار می‌شود اما داده‌ای عبور نمی‌کند. چنین سرورهایی همه بررسی‌های ابری را رد می‌کنند اما کار نمی‌کنند. به همین دلیل سیستم خودمختار (ASN) هر سرور از طریق سرویس رایگان DNS به نام Team Cymru تعیین می‌شود. سرورهای منابعی که سازندگانشان آن‌ها را از روسیه بررسی می‌کنند (IgareckVPN و AetrisVPN) تأییدشده محسوب می‌شوند. سایر سرورها فقط در صورتی می‌مانند که زیرشبکه /24 یا ASN آن‌ها (دست‌کم دو سرور تأییدشده، قابل تنظیم) میان تأییدشده‌ها باشد. اگر تعیین ASN ممکن نباشد یا سرور تأییدشده کم باشد، فیلتر اعمال نمی‌شود.

**۹. انتشار**

نام سرورها به قالب «🇩🇪|🌩️|🔒|⌛ XinZinVPN» تغییر می‌کند. سرورها بر اساس کشور (به ترتیب الفبایی کد کشور) گروه‌بندی می‌شوند و در هر کشور مرتب می‌شوند: ابتدا بهترین کیفیت، سپس جدیدها (🆕)، سپس امن‌ها (🔒) و بعد سریع‌ترها. کلاینت (مثلاً Throne) همچنان می‌تواند پینگ را مرتب کند.

نمادهای نام سرور:

- 🇩🇪 پرچم: کشور خروجی سرور (اگر کشور مشخص نشود، به‌جای پرچم نماد دیگری نمایش داده می‌شود).
- کیفیت بر اساس سرعت دانلود و زمان پاسخ اندازه‌گیری‌شده در بررسی‌ها، با در نظر گرفتن رایگان بودن سرور: ☁️ معمولی، 🌧️ نسبتاً خوب، 🌩️ خوب، ⛈️ بهترین.
- امنیت: 🔒 ترافیک با TLS یا Reality محافظت می‌شود؛ 🔓 رمزنگاری TLS وجود ندارد یا بررسی گواهی غیرفعال است (کلاینت‌هایی مانند Throne این سرورها را ناامن علامت‌گذاری می‌کنند).
- سن: 🆕 سرور کمتر از یک روز در اشتراک بوده است؛ ⌛ یک روز یا بیشتر.

محدودیتی برای تعداد سرورها وجود ندارد: همه سرورهایی که از بررسی‌ها عبور کنند منتشر می‌شوند، حتی اگر کمتر از دفعه قبل باشند. اگر فهرست جدید کاملاً خالی باشد (مثلاً همه منابع در دسترس نباشند)، منتشر نمی‌شود و نسخه قبلی باقی می‌ماند.

اطلاعات سرویس (عنوان، لینک‌ها و یک اعلان شامل تعداد سرورها و کشورها) در ابتدای اشتراک اضافه می‌شود. این اطلاعات در کلاینت‌هایی که از آن پشتیبانی می‌کنند، مانند Throne، نمایش داده می‌شود.

**حافظه نهان و محدودیت زمان.** نتیجه تشخیص کشور و ASN به مدت ۲۴ ساعت و نتیجه بررسی تبلیغات به مدت ۱۲ ساعت نگهداری می‌شود (فایل `cache/node_info.json`)، بنابراین هر ساعت عمدتاً فقط سرورهای جدید دوباره بررسی می‌شوند. برای اینکه اجرا حتماً در محدودیت GitHub Actions (۶۰ دقیقه) بگنجد، بررسی از گره‌های روسیه و بررسی تبلیغات فقط از زمان باقی‌مانده بودجه کلی اجرا (۵۰ دقیقه) استفاده می‌کنند: اگر زمان کم باشد، بررسی از روسیه کوتاه یا رد می‌شود و سرورهای بدون بررسی تبلیغات ❔ می‌گیرند. اشتراک در هر حال منتشر می‌شود. ترنسپورت XHTTP فقط برای سرورهای VLESS منتشر می‌شود، زیرا کلاینت‌ها (مثلاً Throne) آن را برای پروتکل‌های دیگر پشتیبانی نمی‌کنند.

### چگونه از اشتراک استفاده کنیم؟

XinZin VPN یک اشتراک استاندارد به‌شکل فهرستی از لینک‌ها (`vless://`، `vmess://`، `ss://` و غیره) است و با کلاینت‌هایی که امکان وارد کردن اشتراک از طریق URL را دارند، از جمله Throne، NekoBox و HAPP، سازگار است. کارکرد آن در Throne آزمایش شده است؛ در سایر کلاینت‌ها نیز باید به همین شکل وارد شود، اما همه‌جا بررسی نشده است.

**راهنمای کلی:**

۱. لینک اشتراک XinZin VPN را کپی کنید.  
۲. برنامه VPN موردنظر خود را باز کنید.  
۳. وارد بخش پروفایل‌ها یا اشتراک‌ها شوید.  
۴. گزینه افزودن اشتراک از طریق URL را انتخاب کنید.  
۵. لینک کپی‌شده را وارد کرده و ذخیره کنید.  
۶. اشتراک را به‌روزرسانی کنید تا فهرست سرورها دریافت شود.  
۷. سرور موردنظر را انتخاب کرده و متصل شوید.

**NekoBox:**
- برنامه را باز کنید.
- وارد بخش کانفیگ‌ها شوید.
- روی `+` بزنید و گزینه وارد کردن از URL را انتخاب کنید.
- لینک اشتراک را وارد و تأیید کنید.
- کانفیگ‌ها را به‌روزرسانی کرده و سرور دلخواه را انتخاب کنید.

**Throne / HAPP:**
- برنامه را باز کنید.
- به بخش پروفایل‌ها یا اشتراک‌ها بروید.
- یک اشتراک جدید از طریق URL اضافه کنید.
- لینک را وارد و ذخیره کنید.
- فهرست سرورها را به‌روزرسانی کرده و متصل شوید.

*نام گزینه‌ها ممکن است بسته به نسخه برنامه متفاوت باشد.*

### اطلاعات مهم درباره پایداری

XinZin VPN به پروژه‌های شخص ثالث و منابع سرور آن‌ها وابسته است. بنابراین، پایداری دائمی اشتراک و عملکرد بدون مشکل تمام سرورها تضمین نمی‌شود.

سرورها ممکن است بدون اطلاع قبلی از کار بیفتند، حذف شوند یا تغییر کنند. نتایج TCP Ping، URL Test و Speed Test نیز عملکرد مداوم سرورها یا ثابت ماندن سرعت اندازه‌گیری‌شده را تضمین نمی‌کنند.

تمام بررسی‌ها روی سرورهای GitHub خارج از روسیه انجام می‌شوند؛ بنابراین ممکن است سروری که بررسی‌ها را با موفقیت پشت سر گذاشته، برای شما کار نکند، مثلاً به‌دلیل مسدودسازی از سوی ارائه‌دهنده اینترنت. بررسی از گره‌های روسیه این خطر را فقط تا حدی کاهش می‌دهد: این بررسی تنها دسترسی TCP را می‌سنجد و مسدودسازی بر اساس محتوای ترافیک (DPI) را تشخیص نمی‌دهد.

تشخیص موقعیت جغرافیایی سرورها ممکن است دقیق نباشد و پرچم‌های نمایش‌داده‌شده همیشه نشان‌دهنده موقعیت واقعی سرورها نیستند.

### یادداشت‌ها

P.S.

پروژه هنوز در حال توسعه است.

این کد توسط هوش مصنوعی نوشته شده است، زیرا من با پایتون آشنایی ندارم و به‌طور کلی تجربه زیادی در کار با GitHub ندارم. این اشتراک را بیشتر برای استفاده شخصی خودم تهیه می‌کنم، اما از استفاده دیگران از آن نیز استقبال می‌کنم.

### منابع

**مخازن اصلی پروژه‌های مورد استفاده:**

- **IgareckVPN:** https://github.com/igareck/vpn-configs-for-russia
- **AetrisVPN:** https://github.com/flaafix/AetrisVPN
- **FlareFeed:** https://github.com/svinakraft-maker/FlareFeed
- **Subzio:** https://github.com/Subzio/subzio
- **NosokVPN:** https://github.com/aviamastersgh/vpn-free-russia
- **Luxxuria:** https://github.com/luxxuria/harvester
- **FreeVPN:** https://github.com/sakazxc1400-creator/free-vpn-sub
- **FastNodes:** https://github.com/rtwo2/FastNodes


## 🇹🇷 Türkçe (Tr)

# Proje Hakkında

**XinZin VPN**, birçok popüler ve herkese açık VPN yapılandırmasındaki sunucuları tek bir abonelikte birleştiren bir VPN projesidir.

Kullanılan kaynaklar:

1. `AetrisVPN`
2. `NosokVPN`
3. `Subzio`
4. `FlareFeed`
5. `IgareckVPN`
6. `Luxxuria`
7. `FreeVPN`
8. `FastNodes`

Abonelik her saat otomatik olarak güncellenir. Bir güncelleme döngüsü yaklaşık 20–25 dakika sürer.

### Nasıl çalışır?

Sunucu listesinin kalitesini ve güncelliğini korumak için birkaç toplama, filtreleme ve test aşaması uygulanır. Tüm kontroller GitHub Actions sunucularında otomatik olarak çalışır.

**1. Toplama, Normalleştirme ve Yinelenen Sunucuların Kaldırılması**

Sunucular tüm kaynaklardan toplanır. Bağlantılar istemcilerle uyumlu tek bir biçime getirilir: geçersiz ve desteklenmeyen parametreler kaldırılır. Yalnızca VLESS, Trojan, Shadowsocks, VMess, Hysteria2 ve TUIC protokolleri korunur. HTTP ve SOCKS kullanılmaz: güvenilir değildir ve Rusya'daki engellemeleri aşmak için uygun değildir.

Yinelenenler "adres + port" çiftine göre belirlenir: aynı sunucu birden fazla kaynakta varsa ilk sürüm korunur (sıra, kaynakların önceliğine göre belirlenir).

**2. TCP Ping**

Sunucuların temel bağlantı durumu kontrol edilir. Bu işlem, erişilemeyen veya eksik yapılandırmalara sahip sunucuların elenmesini sağlar. UDP tabanlı protokolleri kullanan sunucular (Hysteria2 ve TUIC) bu yöntemle kontrol edilemez, bu nedenle bu kontrol yapılmadan bir sonraki aşamaya geçerler.

**3. sing-box Yapılandırma Kontrolü**

Her sunucu bir sing-box yapılandırmasına dönüştürülür ve doğruluğu kontrol edilir. sing-box'ın çalıştıramadığı sunucular (örneğin desteklenmeyen bir taşıma yöntemi veya geçersiz parametreler nedeniyle) listeden çıkarılır.

**4. URL Test**

Her sunucu üzerinden, yerel bir sing-box proxy aracılığıyla `https://www.wikipedia.org/` sayfası indirilir. Sunucu, belirlenen süre içinde (5 saniye, bir yeniden deneme hakkıyla) sayfanın gerçek içeriğini içeren geçerli bir yanıt döndürürse testi geçer. Kontrol sırasında yanıt süresi de ölçülür.

**5. Speed Test**

URL Test'in ardından, Cloudflare Speed Test kullanılarak her sunucunun indirme hızı ölçülür: yerel bir sing-box proxy üzerinden 1 MB veri indirilir. Hız Mbps cinsinden ölçülür. Testi geçemeyen veya belirlenen minimum hız sınırının (1 Mbps) altında kalan sunucular nihai listeden çıkarılır.

Bu, bağlantı hızının kesin ölçümü değil, yaklaşık bir tahmindir.

**6. Coğrafi Konum Belirleme**

Ülke, sunucunun internete çıktığı IP adresine göre belirlenir: sunucu üzerinden en fazla beş coğrafi konum servisine (Cloudflare, ip-api.com, ipwho.is, ipinfo.io, ipapi.co) sorgu yapılır ve yanıtlar karşılaştırılır. CDN arkasında çalışan sunucularda bayrak, trafiğin çıktığı ülkeyi gösterir; sunucunun fiziksel konumunu göstermez.

Konum belirlenemezse ülke bayrağı yerine 🇽🇽 simgesi gösterilir.

**7. Rusya Çıkışlı Sunucuların Kaldırılması**

Çıkış IP adresi Rusya'da bulunan sunucular listeden çıkarılır.

**8. Rusya Düğümlerinden Kontrol**

Her sunucunun TCP erişilebilirliği ayrıca check-host.net servisinin birkaç Rusya düğümünden kontrol edilir. Sunucu yalnızca yanıt veren tüm düğümlerden erişilemiyorsa kaldırılır (en az iki düğümün yanıt vermesi gerekir). Sonuçlar 12 saat boyunca saklanır.

Bu kontrol, UDP tabanlı protokolleri kullanan sunuculara ve Rusya odaklı IgareckVPN ile AetrisVPN listelerindeki sunuculara uygulanmaz. Kontrol servisi kullanılamıyorsa bu aşama atlanır ve hiçbir sunucu kaldırılmaz.

Rusya düğümlerinden yapılan kontrolden önce IP aralıklarına göre bir filtre uygulanır. Rusya'da bazı barındırma sağlayıcılarının ve CDN'lerin tüm IP aralıklarına giden yurt dışı trafiği ilk ~16 KB'tan sonra kesilir: bağlantı kurulur ama veri akmaz. Bu tür sunucular buluttaki tüm kontrolleri geçer ama çalışmaz. Bu nedenle her sunucunun otonom sistemi (ASN) ücretsiz Team Cymru DNS hizmetiyle belirlenir. Yazarlarının Rusya'dan doğruladığı kaynaklardaki (IgareckVPN, AetrisVPN) sunucular doğrulanmış sayılır. Diğer sunucular yalnızca /24 alt ağı veya ASN'si (en az iki doğrulanmış sunucu, ayarlanabilir) doğrulananlar arasındaysa kalır. ASN belirlenemezse veya doğrulanmış sunucu çok azsa filtre uygulanmaz.

**9. Yayınlama**

Sunucular "🇩🇪|🌩️|🔒|⌛ XinZinVPN" biçiminde yeniden adlandırılır. Sunucular ülkeye göre (ülke kodunun alfabetik sırasına göre) gruplanır ve her ülkenin içinde şöyle sıralanır: önce en iyi kalite, sonra yeniler (🆕), sonra güvenli olanlar (🔒), sonra daha hızlı olanlar. İstemci (örneğin Throne) isterse kendi ping sıralamasını yapabilir.

Adın içindeki simgeler:

- 🇩🇪 bayrak: sunucunun çıkış ülkesi (ülke belirlenemezse bayrak yerine başka bir simge gösterilir).
- Kalite, kontroller sırasında ölçülen indirme hızına ve yanıt süresine göre, ücretsiz bir sunucu olduğu göz önünde bulundurularak: ☁️ sıradan, 🌧️ fena değil, 🌩️ iyi, ⛈️ en iyi.
- Güvenlik: 🔒 trafik TLS veya Reality ile korunur; 🔓 TLS şifrelemesi yoktur veya sertifika doğrulaması kapalıdır (Throne gibi istemciler bu sunucuları güvensiz olarak işaretler).
- Yaş: 🆕 sunucu abonelikte bir günden kısa süredir bulunuyor; ⌛ bir gün veya daha uzun.

Sunucu sayısına sınır yoktur: kontrolleri geçen tüm sunucular, önceki seferden az olsalar bile yayınlanır. Yeni liste tamamen boş çıkarsa (örneğin tüm kaynaklara erişilemediyse) yayınlanmaz ve önceki sürüm korunur.

Aboneliğin başına hizmet bilgileri (başlık, bağlantılar ve sunucu ile ülke sayısını içeren bir duyuru) eklenir. Bu bilgiler, bunu destekleyen istemcilerde (örneğin Throne) görüntülenir.

**Önbellek ve süre sınırı.** Ülke ve ASN tespit sonuçları 24 saat, reklam kontrolü sonucu 12 saat saklanır (`cache/node_info.json` dosyası); böylece her saat çoğunlukla yalnızca yeni sunucular yeniden kontrol edilir. Çalışmanın GitHub Actions sınırına (60 dakika) kesin olarak sığması için Rusya düğümlerinden yapılan kontrol ve reklam kontrolü yalnızca toplam çalışma bütçesinden (50 dakika) kalan süreyi kullanır: süre azsa Rusya kontrolü kısaltılır veya atlanır, reklam kontrolü yapılmayan sunuculara ❔ konur. Abonelik her durumda yayınlanır. XHTTP aktarımı yalnızca VLESS sunucuları için yayınlanır, çünkü istemciler (örneğin Throne) bunu diğer protokoller için desteklemez.

### Abonelik nasıl kullanılır?

XinZin VPN, bağlantı listesi biçiminde (`vless://`, `vmess://`, `ss://` vb.) standart bir aboneliktir ve URL üzerinden abonelik içe aktarabilen Throne, NekoBox ve HAPP gibi istemcilerle uyumludur. Throne'da çalıştığı test edilmiştir; diğer istemcilerde de aynı şekilde içe aktarılması gerekir, ancak her yerde doğrulanmamıştır.

**Genel kurulum rehberi:**

1. XinZin VPN abonelik bağlantısını kopyalayın.
2. Kullandığınız VPN uygulamasını açın.
3. Profil veya abonelik yönetimi bölümüne gidin.
4. URL üzerinden abonelik ekleme seçeneğini seçin.
5. Kopyaladığınız bağlantıyı yapıştırıp kaydedin.
6. Sunucu listesini indirmek için aboneliği güncelleyin.
7. İstediğiniz sunucuyu seçerek bağlantı kurun.

**NekoBox:**
- Uygulamayı açın.
- Yapılandırmalar bölümüne gidin.
- `+` simgesine dokunun ve URL üzerinden içe aktarma seçeneğini seçin.
- Abonelik bağlantısını yapıştırıp onaylayın.
- Yapılandırmayı güncelleyin ve bir sunucu seçin.

**Throne / HAPP:**
- Uygulamayı açın.
- Profil veya abonelikler bölümüne gidin.
- URL kullanarak yeni bir abonelik ekleyin.
- Bağlantıyı yapıştırıp kaydedin.
- Sunucu listesini güncelleyerek istediğiniz sunucuya bağlanın.

*Menü adları uygulama sürümüne göre değişiklik gösterebilir.*

### Kararlılık Hakkında Önemli Bilgi

XinZin VPN, üçüncü taraf projelere ve onların sunucu kaynaklarına bağlıdır. Bu nedenle aboneliğin sürekli kararlı çalışması ve tüm sunucuların kullanılabilirliği garanti edilemez.

Sunucular önceden haber verilmeksizin çalışmayı durdurabilir, kaldırılabilir veya değiştirilebilir. TCP Ping, URL Test ve Speed Test sonuçları sunucuların sürekli çalışacağını veya ölçülen hızın değişmeden kalacağını garanti etmez.

Tüm kontroller Rusya dışındaki GitHub sunucularında yapılır; bu nedenle kontrolleri geçen bir sunucu sizin için yine de çalışmayabilir, örneğin internet sağlayıcınızın engellemeleri nedeniyle. Rusya düğümlerinden yapılan kontrol bu riski yalnızca kısmen azaltır: yalnızca TCP erişilebilirliğini kontrol eder ve trafik içeriğine dayalı engellemeyi (DPI) tespit etmez.

Sunucuların coğrafi konumları yanlış tespit edilebilir. Gösterilen ülke bayrakları her zaman sunucuların gerçek konumunu yansıtmayabilir.

### Notlar

P.S.

Proje geliştirme aşamasındadır.

Bu kod, Python bilmediğim ve genel olarak GitHub konusunda deneyimim olmadığı için yapay zekâ tarafından yazılmıştır. Bu aboneliği öncelikle kendim kullanmak için hazırlıyorum, ancak başkalarının da kullanmasına karşı değilim.

### Kaynaklar

**Kullanılan aboneliklerin kaynak depoları:**

- **IgareckVPN:** https://github.com/igareck/vpn-configs-for-russia
- **AetrisVPN:** https://github.com/flaafix/AetrisVPN
- **FlareFeed:** https://github.com/svinakraft-maker/FlareFeed
- **Subzio:** https://github.com/Subzio/subzio
- **NosokVPN:** https://github.com/aviamastersgh/vpn-free-russia
- **Luxxuria:** https://github.com/luxxuria/harvester
- **FreeVPN:** https://github.com/sakazxc1400-creator/free-vpn-sub
- **FastNodes:** https://github.com/rtwo2/FastNodes


## 🇨🇳 简体中文 (Zh-CN)

# 关于项目

**XinZin VPN** 是一个聚合型 VPN 订阅项目，将多个热门公开配置中的服务器整合到一个订阅中。

目前使用的来源包括：

1. `AetrisVPN`
2. `NosokVPN`
3. `Subzio`
4. `FlareFeed`
5. `IgareckVPN`
6. `Luxxuria`
7. `FreeVPN`
8. `FastNodes`

订阅每小时自动更新一次，一个更新周期大约需要 20–25 分钟。

### 工作原理

为了保证服务器列表的质量和可用性，项目会执行多个收集、筛选和测试步骤。所有检测都在 GitHub Actions 服务器上自动运行。

**1. 收集、规范化与去重**

首先从所有来源收集服务器。链接会被整理为客户端可以接受的统一格式，无效或不受支持的参数会被删除。仅保留 VLESS、Trojan、Shadowsocks、VMess、Hysteria2 和 TUIC 协议。不使用 HTTP 和 SOCKS：它们不可靠，也不适合用于绕过俄罗斯的封锁。

去重依据“地址 + 端口”：如果同一台服务器出现在多个来源中，则保留第一个版本（顺序由来源的优先级决定）。

**2. TCP Ping**

随后进行 TCP 连接测试，初步检查服务器的可访问性，并筛除不可用或配置不完整的节点。基于 UDP 的协议（Hysteria2 和 TUIC）无法用这种方式检测，因此它们会跳过此检测，直接进入下一步。

**3. sing-box 配置检查**

每台服务器都会被转换为 sing-box 配置并检查其有效性。sing-box 无法运行的服务器（例如由于传输方式不受支持或参数无效）会被排除。

**4. URL Test**

通过每台服务器，使用本地 sing-box 代理下载页面 `https://www.wikipedia.org/`。如果服务器在规定时间内（5 秒，可重试一次）返回包含真实页面内容的有效响应，则通过测试。检测过程中还会测量响应时间。

**5. Speed Test**

完成 URL Test 后，使用 Cloudflare Speed Test 测试每台服务器的下载速度：通过本地 sing-box 代理下载 1 MB 数据。速度以 Mbps 为单位测量。未能通过测试或速度低于最低阈值（1 Mbps）的服务器将从最终列表中移除。

这只是一个近似估计，并非对连接速度的精确测量。

**6. 地理位置识别**

国家依据服务器访问互联网所使用的出口 IP 地址确定：通过服务器最多查询五个地理位置服务（Cloudflare、ip-api.com、ipwho.is、ipinfo.io、ipapi.co），并对比它们的结果。对于使用 CDN 的服务器，旗帜显示的是流量出口所在的国家，而不是服务器的实际物理位置。

如果无法识别服务器的位置，则显示 🇽🇽 图标，而不是国家旗帜。

**7. 排除出口位于俄罗斯的服务器**

出口 IP 地址位于俄罗斯的服务器会从列表中移除。

**8. 来自俄罗斯节点的检测**

此外，还会通过 check-host.net 服务的多个俄罗斯节点检测每台服务器的 TCP 可达性。只有当所有有响应的节点都无法访问该服务器时才会将其移除（至少需要两个节点响应）。检测结果会缓存 12 小时。

此检测不适用于基于 UDP 的协议的服务器，也不适用于面向俄罗斯的 IgareckVPN 和 AetrisVPN 列表中的服务器。如果检测服务不可用，则跳过此步骤，不会移除任何服务器。

在使用俄罗斯节点检测之前，会先按 IP 段进行过滤。在俄罗斯，前往部分托管商和 CDN 整段 IP 的境外流量会在前约 16 KB 之后被中断：连接可以建立，但数据不再传输。这类服务器能通过云端的所有检测，却无法使用。因此会通过免费的 Team Cymru DNS 服务确定每台服务器的自治系统（ASN）。来源作者在俄罗斯本地验证过的列表（IgareckVPN、AetrisVPN）中的服务器视为已验证。其他服务器只有在其 /24 子网或其 ASN（至少两台已验证服务器，可配置）出现在已验证服务器中时才会保留。如果无法确定 ASN 或已验证服务器太少，则不应用该过滤。

**9. 发布**

服务器会被重命名为“🇩🇪|🌩️|🔒|⌛ XinZinVPN”的格式。服务器按国家分组（按国家代码字母顺序），每个国家内部依次排序：质量最好的优先，然后是新服务器（🆕），然后是安全的（🔒），然后是速度更快的。客户端（例如 Throne）仍可自行按延迟排序。

名称中的图标：

- 🇩🇪 旗帜：服务器出口所在的国家（无法确定国家时，会显示其他图标代替旗帜）。
- 质量：根据检测时测得的下载速度和响应时间，并按免费服务器的标准评定：☁️ 一般，🌧️ 不错，🌩️ 良好，⛈️ 最佳。
- 安全性：🔒 流量由 TLS 或 Reality 保护；🔓 没有 TLS 加密或已关闭证书验证（Throne 等客户端会将这类服务器标记为不安全）。
- 时间：🆕 服务器在订阅中不足一天；⌛ 一天或更久。

服务器数量没有限制：所有通过检查的服务器都会发布，即使比上次少。如果新列表完全为空（例如所有来源都无法访问），则不会发布，并保留上一个版本。

订阅开头会添加服务信息（名称、链接，以及包含服务器和国家数量的公告）。支持此类信息的客户端（例如 Throne）会显示这些内容。

**缓存与时间限制。** 国家和 ASN 的识别结果保留 24 小时，广告检测结果保留 12 小时（文件 `cache/node_info.json`），因此每小时主要只重新检测新服务器。为确保一次运行不超过 GitHub Actions 的限制（60 分钟），来自俄罗斯节点的检测和广告检测只使用整体运行预算（50 分钟）中剩余的时间：时间不足时，俄罗斯节点检测会缩短或跳过，未完成广告检测的服务器会标记为 ❔。订阅在任何情况下都会发布。XHTTP 传输仅对 VLESS 服务器发布，因为客户端（例如 Throne）对其他协议不支持该传输。

### 如何使用订阅？

XinZin VPN 是以链接列表形式（`vless://`、`vmess://`、`ss://` 等）提供的标准订阅，适用于支持通过 URL 导入订阅的客户端，包括 Throne、NekoBox 和 HAPP。已在 Throne 中测试通过；其他客户端应以同样方式导入，但并未在所有客户端中验证。

**通用使用教程：**

1. 复制 XinZin VPN 的订阅链接。
2. 打开你使用的 VPN 客户端。
3. 进入配置文件或订阅管理页面。
4. 选择通过 URL 添加订阅。
5. 粘贴订阅链接并保存。
6. 更新订阅以获取服务器列表。
7. 选择一个服务器并连接。

**NekoBox：**
- 打开应用。
- 进入配置页面。
- 点击 `+`，选择通过 URL 导入。
- 粘贴订阅链接并确认。
- 更新配置，然后选择服务器。

**Throne / HAPP：**
- 打开应用。
- 进入配置文件或订阅页面。
- 通过 URL 添加新的订阅。
- 粘贴链接并保存。
- 更新服务器列表，然后选择服务器连接。

*不同版本的应用可能使用不同的菜单名称。*

### 稳定性重要说明

XinZin VPN 依赖第三方项目及其服务器来源，因此无法保证订阅始终稳定，也无法保证所有服务器持续可用。

服务器可能在没有提前通知的情况下停止工作、被移除或发生变化。TCP Ping、URL Test 和 Speed Test 的测试结果也不代表服务器能够持续正常运行，或测得的速度始终保持不变。

所有检测都在位于俄罗斯境外的 GitHub 服务器上进行，因此通过检测的服务器在你那里仍可能无法使用，例如由于网络运营商的封锁。来自俄罗斯节点的检测只能部分降低这一风险：它仅检查 TCP 可达性，无法发现基于流量内容的封锁（DPI）。

服务器的地理位置识别可能存在误差，显示的国家旗帜不一定与服务器的实际所在地相符。

### 说明

P.S.

项目仍在开发中。

这段代码是由人工智能编写的，因为我不懂 Python，而且总体来说对 GitHub 也不熟悉。我创建这个订阅主要是为了自己使用，不过也欢迎其他人使用。

### 资源

**所使用订阅的源代码仓库：**

- **IgareckVPN:** https://github.com/igareck/vpn-configs-for-russia
- **AetrisVPN:** https://github.com/flaafix/AetrisVPN
- **FlareFeed:** https://github.com/svinakraft-maker/FlareFeed
- **Subzio:** https://github.com/Subzio/subzio
- **NosokVPN:** https://github.com/aviamastersgh/vpn-free-russia
- **Luxxuria:** https://github.com/luxxuria/harvester
- **FreeVPN:** https://github.com/sakazxc1400-creator/free-vpn-sub
- **FastNodes:** https://github.com/rtwo2/FastNodes

Developed by Fafix
