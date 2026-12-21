"""Translate the bundled template and application statuses only, never user content."""
import re

_PAIRS = """
Общий чат|Group chat
Екатеринбург|Yekaterinburg
Россия|Russia
Все города|All cities
Моя нода|My node
Моя станция|My station
Сменить тему|Toggle theme
Настройки передачи|TX settings
Настройки|Settings
Канал|Channel
Добавить канал|Add channel
Написать сообщение|Write a message
Поиск по имени или ID ноды|Search by name or node ID
Передать в эфир|Transmit over radio
Отправить позицию|Send position
Отправить|Send
Легенда|Legend
Подключить|Connect
Отключить|Disconnect
Разрешить передачу до закрытия страницы|Enable transmission until this page closes
Усиление TX|TX gain
Проверьте антенну TX и допустимую мощность.|Check your TX antenna and permitted power level.
Каналы с общедоступным ключом|Channels use public key
Передача видна другим участникам.|Other participants can read your transmissions.
Читать MQTT выбранного региона|Read MQTT for this region
без TLS|no TLS
OK в MQTT|OK to MQTT
разрешить шлюзам публикацию|allow gateway uploads
Публиковать свои пакеты в MQTT|Publish my packets to MQTT
Только Екатеринбург.|Yekaterinburg only.
Новые сообщения, объявления и подтверждённые позиции после TX также уйдут через интернет.|New messages, announcements and confirmed positions also go online after TX.
Собственная публикация не подтверждает радиосвязь.|Your own upload does not confirm radio reception.
Объявить ноду в эфире|Announce node over radio
Широта|Latitude
Долгота|Longitude
Высота над уровнем моря|Altitude above sea level
Не указана|Not set
Сохранить|Save
Сохранено|Saved
Сначала сохраните высоту|Save the altitude first
Координаты станут публичными.|Coordinates will be public.
Можно указать приблизительную точку.|You can enter an approximate location.
хранит историю позиций до 30 дней|keeps location history for up to 30 days
Журнал TX|TX log
Считать ноду неактивной через|Mark nodes inactive after
Скрыть неактивные ноды|Hide inactive nodes
Прокручивать чат к новым сообщениям|Scroll to new messages
Готово|Done
Роль не получена|Unknown role
Нет связи|Offline
Имя канала на той же частоте с ключом|Channel name on the same frequency with key
Укажите широту и долготу|Enter latitude and longitude
Передать публично|Share publicly
высота|altitude
в канал|on channel
и напрямую в MQTT|and directly to MQTT
с разрешением публикации в MQTT|with MQTT upload permission
без разрешения MQTT|without MQTT permission
Нет передач|No transmissions
Только чтение через MQTT|Read-only MQTT
не подключён|disconnected
Только приём|Receive only
выключен|off
Передача через|Transmit via
только что|just now
мин назад|min ago
ч назад|h ago
Город|City
Источник|Source
Обновлено|Updated
Роль|Role
Ждём NodeInfo|Awaiting NodeInfo
Модем|Modem
Устройство|Device
Прошивка|Firmware
Высота|Altitude
Позиция|Position
Заряд|Battery
От сети|External power
Напряжение|Voltage
Загрузка|Channel use
Время TX|TX airtime
приём|receiving
ошибка|error
нет связи|offline
Стандартные каналы|Standard channels
Слот|Slot
Пакетов|Packets
Сообщений|Messages
Вы|You
Пока нет сообщений|No messages yet
Включите MQTT в настройках|Enable MQTT in settings
Ожидаем сообщения со всей России|Waiting for messages from across Russia
Здесь появятся принятые сообщения канала|Incoming channel messages will appear here
Подключите PlutoSDR или включите чтение MQTT в настройках|Connect PlutoSDR or enable MQTT in settings
без координат|no coordinates
Ноды не найдены|No nodes found
Ноды|Nodes
На карте|On map
Нет связи с программой|Cannot reach PlutoMesh
Отключён|Disconnected
Замечено в MQTT|Seen on MQTT
Повтор в эфире|Radio repeat heard
TX без подтверждения|TX unconfirmed
Своя публикация видна в MQTT|Own upload seen on MQTT
MQTT ожидается|Waiting for MQTT
Другой шлюз MQTT|Other MQTT gateway
нет подключения|disconnected
неверный пакет|invalid packet
Отправлено в MQTT · нет эха|Sent to MQTT, no echo
Ошибка|Error
Выберите радиоканал|Select a radio channel
Усиление вне диапазона|Gain out of range
Проверьте длину текста|Check message length
Текст|Text
Нода|Node
Укажите и подтвердите координаты|Enter and confirm coordinates
Для публикации выберите Екатеринбург, включите OK в MQTT и дождитесь подписки|Select Yekaterinburg, enable OK to MQTT and wait for subscription
В очереди|Queued
Остановлено|Stopped
Буфер TX принят · доставка неизвестна|TX buffer accepted, delivery unknown
Подписка|Subscribing
Нет связи · повтор|Disconnected, retrying
Связь потеряна|Connection lost
Отказ|Denied
Приём|Receiving
Подключение|Connecting
Перегрузка декодера|Decoder overload
Отменено|Cancelled
Нужно уникальное имя до 11 байт без совпадения хеша канала|Choose a unique name up to 11 bytes without a channel hash collision
Приёмник уже работает|Receiver already running
Сначала подключите PlutoSDR|Connect PlutoSDR first
Передатчик занят|Transmitter busy
Неизвестная команда|Unknown command
Укажите целую высоту от -500 до 100000 м|Enter an integer altitude from -500 to 100000 m
Неполная запись IQ в буфер|Incomplete IQ buffer write
МГц|MHz
кГц|kHz
дБFS|dBFS
дБ|dB
м|m
ч|h
Б|B
В|V
"""
WORDS=dict(pair.split('|') for pair in _PAIRS.strip().splitlines())
pattern=re.compile('|'.join(map(re.escape,sorted(WORDS,key=len,reverse=True))))

def translate(text):
    return pattern.sub(lambda match:WORDS[match[0]],text)

def template(html):
    return translate(html.replace('lang="ru"','lang="en"').replace('868,825','868.825')
                     .replace('Русский','Russian').replace('Язык / Language','Language')
                     )

def english_state(data):
    result=dict(data)
    for field in ('rx','mqtt','decoder','txStatus'):
        if field in data:result[field]=translate(data[field])
    for key in ('messages','txLog'):
        result[key]=[{k:translate(v) if k in ('kind','status') or (k=='source' and item.get('id')==data['me']) else v
                      for k,v in item.items()} for item in data[key]]
    if data['me'] in data['nodes']:
        result['nodes']=dict(data['nodes'])
        result['nodes'][data['me']]=dict(data['nodes'][data['me']],source='My node · TX')
    return result
