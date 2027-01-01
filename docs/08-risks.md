# Risk register

| ID | Risk | Impact | Likelihood | What we do about it | State |
|---|---|---|---|---|---|
| TR-01 | Drift and vibration disturb the count | High | Medium | Median and adaptive filter, creep follower, rubber feet. Zero drift coefficient per channel | Filter tested. Real drift needs a soak test |
| TR-02 | Data lost in a network failure | High | Low | Flash queue, confirmed delivery | Tested with 10,001 records |
| TR-03 | Restart when mains fails | High | Low | Load sharing that conducts before it switches | Simulated. Needs a scope trace |
| TR-04 | Load-cell creep and hysteresis | Medium | Medium | Overload stops, recalibration from the dashboard | Needs hardware |
| TR-05 | Autorouted board has radio or noise problems | Medium | Medium | Engineer's review, batch of five first | Open |
| TR-06 | Two people share one card, or one person borrows one | Medium | High | Alarm shows the card, not the person. Agree house rules | Accepted |
| SR-01 | Parts arrive late | High | Medium | Common parts with local stock. ADS1232 and PN532 as alternatives need a small redesign | Open |
| SR-02 | Cost above target | High | Medium | LKR 11,050 estimated against 12,000 | Needs quotations |
| SR-03 | 3D printing is slow | Medium | Medium | Four parts, no supports for the platform. Injection moulding above about 500 units | Open |
| ER-01 | Humidity corrodes the board | High | High | Conformal coating, gasket, louvres facing down | Needs a humidity test |
| ER-02 | Heat damages the battery | High | Medium | Charging stops at about 45 °C. Dashboard alarm | Designed |
| ER-03 | Something heavy falls on the platform | High | Medium | Stops limit the travel to 1.2 mm | Needs a drop test |
| SE-01 | A stolen node reveals its keys | Medium | Low | Each node has its own login that can be deleted. Turn on flash encryption in production | Partly open |
| SE-02 | Signing key for updates is lost | High | Low | `deploy/backup.sh` saves it. Keep a copy offline | Process |
| MA-01 | Forecast disappoints on real data | Medium | Medium | Range shown, error shown, method chosen per item | Needs pilot data |
| RE-01 | Radio approval missing | High | Medium | The ESP32 module is pre-certified abroad. Clarify type approval with TRCSL before selling, and CE or other marks before export | Open |
| RE-02 | Used as a trade scale | High | Low | Manual says: for stock control, not for selling by weight | Done |
