# StockSense user manual

StockSense is for stock control. It is not a trade scale: do not use it to sell goods by weight.

## Safety

- Use a 5 V, 2 A USB-C supply. Do not connect 12 V.
- The node contains a lithium-ion battery. Do not open, crush or heat it. If the housing is swollen or hot, unplug it, take it outside and do not use it again.
- Keep liquids away. The housing resists splashes, not immersion.
- Do not load a platform beyond the weight on its label.

## Set up a node

You need an administrator account, your Wi-Fi name and password, and a phone.

1. In the dashboard open **Settings, Nodes, Add**. Enter the node ID from the label, a name and the site. Write down the claim code. It is shown once.
2. Plug in the node. The green light blinks fast. If it does not, hold the button for 5 seconds.
3. On the phone, join the Wi-Fi network `StockSense-` followed by four characters. The password is the last eight characters of the node ID.
4. The set-up page opens. If not, go to `http://192.168.4.1`. Enter your Wi-Fi, the server address and the claim code. For a private server, paste its certificate (`ca.crt`).
5. The node restarts. When the green light stays on, it is connected.

## Calibrate each platform once

Open **Settings, Nodes, Calibrate** and choose the scale input.

1. Put the empty bin on the platform, wait three seconds, press **Set zero**.
2. Add a known weight, best about half of the maximum, wait three seconds, press **Set scale**.
3. Take the weight out. The reading should go back to zero.

Repeat this every six months and after moving the shelf.

## Add items and bins

1. **Settings, Items, Add.** The weight of one piece matters most. Weigh 20 or more together and let the form work it out.
2. **Settings, Bins, Add.** Choose the item, node and scale input. Set the quantity when full and the level for a warning.
3. Open the bin and press **Print label**. The QR code opens the bin's page on any phone.
4. Fill the bin. The count appears in about a second.

## Every day

| You want to | Do this |
|---|---|
| Take stock | Hold your card to the reader, then take the items within 30 seconds |
| Add stock | Just put it in |
| See what is low | **Overview**: yellow bins are low, red outlines are empty |
| Answer an alarm | **Alerts**: "I'm on it" tells others. "Close alert" asks whether it was legitimate or a loss |
| Order | **Reorder**: check the quantity, order from your supplier, press **Record order**. When it arrives, press **Received** |
| Check a bin | Count it by hand, open the bin, **Enter a hand count** |
| Make a report | **Reports**: choose dates, download PDF, Excel or CSV |

## Alerts on your phone

**Settings, My account**: choose e-mail, SMS or WhatsApp and whether you want all alerts or only urgent ones. Your administrator has to connect the SMS and WhatsApp service first.

## When something is wrong

| You see | Try this |
|---|---|
| Count is off by a little | Is something leaning on the bin? Set zero and calibrate again. Check the weight of one piece |
| "Check sensor" | Look at the load-cell plug |
| Node offline, green light off | Wi-Fi is down. Counting goes on and is sent later |
| Node offline, green slow blink | Wi-Fi works, the server does not. Call your administrator |
| Red slow blink | The node runs on battery. Check the supply |
| Buzzer will not stop | Press the button briefly, or hold a known card to the reader |
| Alarm although a card was used | More than 30 seconds passed, or the card is not in **Settings, Staff cards** |
| Changed the Wi-Fi password | Hold the button for 5 seconds. Ask for a new claim code: **Settings, Nodes, New code** |

## What the lights mean

Green on: connected. Green slow: no server. Green fast: set-up. Red on: alarm or fault. Red slow: on battery.
