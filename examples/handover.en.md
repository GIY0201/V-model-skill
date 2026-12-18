<!-- SPDX-License-Identifier: MPL-2.0 -->

[← Back to the README](../README.en.md)

# Café handover

This is a fictional design. A customer can change a drink until the barista starts preparing it. The team has planned the tests below but has not run them.

Start with a version check on the server, then connect the order screen. Try changing the order while the screen is open. Finally, have two people act out the handover.

| ID | What to design | What to observe |
| --- | --- | --- |
| G-01 | The next barista prepares the customer's final order. | V-01 · After a hot drink is changed to iced, the next barista prepares it iced. |
| R-01 | Start only if the displayed version matches the current order. | V-02 · Reject the old version after an edit. Accept the confirmed new version once. |
| R-02 | Keep preparation on hold if the order cannot be verified. | V-03 · While offline, keep start disabled until the current order is verified. |
| I-01 | The screen submits the order ID and version. The server returns started, changed, or unavailable. | V-04 · Send an old version from the screen. The server returns changed and the screen requests confirmation. |
| D-01 | Compare the expected version and mark preparation started in a single server operation. | V-05 · A version mismatch leaves the order unstarted. |

<details>
<summary>Example record for the checker</summary>

```vmodel
{
  "project": "cafe-handover", "rev": "r1", "target": "demo-01", "env": "simulation",
  "items": {
    "G-01": {"text":"The next barista prepares the customer's final order."},
    "R-01": {"text":"Start only if the displayed version matches the current order.","refs":["G-01"]},
    "R-02": {"text":"Keep preparation on hold if the order cannot be verified.","refs":["G-01"]},
    "D-01": {"text":"Compare the expected version and mark preparation started in a single server operation.","refs":["R-01"],"component":true},
    "D-02": {"text":"The screen shows the latest order and requires confirmation after a change.","refs":["R-01","R-02"]},
    "I-01": {"text":"The screen submits the order ID and version. The server returns started, changed, or unavailable.","refs":["D-01","D-02"]},
    "M-01": {"text":"Implement the version check on the server.","refs":["D-01"]},
    "M-02": {"text":"Connect the screen and handle changes and outages.","refs":["D-02","I-01","M-01"]},
    "V-01": {"text":"After a hot drink is changed to iced, the next barista prepares it iced.","refs":["G-01"],"level":"use"},
    "V-02": {"text":"Reject the old version after an edit. Accept the confirmed new version once.","refs":["R-01","M-02"],"level":"system"},
    "V-03": {"text":"While offline, keep start disabled until the current order is verified.","refs":["R-02","M-02"],"level":"system"},
    "V-04": {"text":"Send an old version from the screen. The server returns changed and the screen requests confirmation.","refs":["I-01","M-02"],"level":"integration"},
    "V-05": {"text":"A version mismatch leaves the order unstarted.","refs":["D-01","M-01"],"level":"unit"}
  }
}
```

</details>

## What if the rule changes?

Follow the links from R-01 to the affected decisions and tests. Confirm the impact against the actual workflow before repeating any tests.

```sh
python3 plan-system-development/scripts/check_design.py examples/handover.en.md --changed R-01
```
