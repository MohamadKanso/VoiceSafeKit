SpokenPII v1: 580 sentences (270 written PII, 270 spoken PII, 40 tricky no-PII).

| Detector | Written PII protected | Spoken PII protected | False alarms on no-PII | Median latency |
|---|---:|---:|---:|---:|
| VoiceSafeKit 0.7.1 | 100% | 100% | 0% | 0.08 ms |
| VoiceSafeKit 0.7.1 (spoken mode off) | 100% | 11% | 0% | 0.06 ms |
| Microsoft Presidio | 86% | 21% | 45% | 2.59 ms |

Spoken PII protected, by type:

| Type | VoiceSafeKit 0.7.1 | VoiceSafeKit 0.7.1 (spoken mode off) | Microsoft Presidio |
|---|---:|---:|---:|
| card | 100% | 0% | 0% |
| dob | 100% | 0% | 77% |
| email | 100% | 0% | 0% |
| name | 100% | 100% | 97% |
| otp | 100% | 0% | 3% |
| passport | 100% | 0% | 0% |
| phone | 100% | 0% | 0% |
| pin | 100% | 0% | 13% |
| ssn | 100% | 0% | 3% |
