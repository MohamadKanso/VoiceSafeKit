# Everyday wording

Produced by `benchmarks/everyday.py --presidio` on 19 December 2026 with VoiceSafeKit 0.7.1 and
Microsoft Presidio 2.2 (spaCy `en_core_web_lg`). One sentence at a time, no call context.
The set was written without looking at the rules; 0.7.1 was tuned on a separate set of 115
sentences and this one was scored once. VoiceSafeKit 0.7.0 on the same set: 68% (73/108), 0/30.

Everyday wording: 108 sentences with a detail, 30 without.

| Detector | Details protected | False alarms on sentences with none |
|---|---:|---:|
| VoiceSafeKit 0.7.1 | 84% (91/108) | 0% (0/30) |
| Microsoft Presidio | 65% (70/108) | 43% (13/30) |

| Type | VoiceSafeKit 0.7.1 | Microsoft Presidio |
|---|---:|---:|
| card | 12/12 | 10/12 |
| dob | 7/12 | 12/12 |
| email | 12/12 | 7/12 |
| name | 5/12 | 11/12 |
| otp | 10/12 | 4/12 |
| passport | 12/12 | 4/12 |
| phone | 12/12 | 9/12 |
| pin | 10/12 | 3/12 |
| ssn | 11/12 | 10/12 |

VoiceSafeKit 0.7.1 missed:
- `b-013` (dob): the date of birth on the account is January 17th, 1975
- `b-045` (pin): the four digit number I use at the cash machine is 3316
- `b-050` (otp): sorry, that one expired, new one's 319460
- `b-052` (name): my full name is Thandiwe Ndlovu
- `b-054` (pin): is it okay to tell you my pin? it's 6043
- `b-057` (otp): I've got a text from you guys, 3381, is that the one?
- `b-065` (name): yeah so, Siobhan O'Sullivan, that's me
- `b-066` (ssn): last four's 2259, the full thing's 334-71-2259
- `b-074` (dob): it's 2/28/1983
- `b-090` (name): um, I'm calling for my dad, his name's Rajesh Venkataraman
- `b-099` (dob): it's 05-01-2001, that's my date of birth
- `b-100` (name): first name Lars, surname Lindqvist
- `b-106` (dob): born in 1999 on the 1st of December
- `b-108` (name): it'll be under Nguyen, Minh Nguyen
- `b-118` (name): the account's in my wife's name, Yuki Takahashi
- `b-129` (dob): I'm a September baby, 12th of September 1990
- `b-137` (name): this is farah haddad calling about my account
