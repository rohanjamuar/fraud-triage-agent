"""Synthetic home and motor claims for testing the fraud triage agent (seed 42). No real customers."""
import json, random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
HERE = Path(__file__).parent
FIRST = ["Alex", "Priya", "Sam", "Jordan", "Mei", "Liam", "Aisha", "Noah", "Olivia", "Ravi"]
LAST = ["Nguyen", "Smith", "Patel", "Brown", "Chen", "Wilson", "Khan", "Taylor"]
SUBURBS = [("Penrith", "NSW"), ("Parramatta", "NSW"), ("Gosford", "NSW"), ("Logan", "QLD"), ("Geelong", "VIC")]

clean_stories = ["Storm on {d} brought a tree branch down onto the roof, water came through the ceiling in the lounge. Photos and a roofer quote attached.",
                 "Rear-ended at the lights on {d}. Other driver admitted fault, police event number provided and dashcam footage attached.",
                 "Hail on {d} dented the car bonnet and roof while parked at home. Neighbours had the same damage.",
                 "Burst pipe under the kitchen sink on {d}, plumber attended same day and invoice attached."]
risky_stories = ["Storm on {d} damaged the roof and destroyed a new 85 inch TV, laptop and jewellery. No receipts, items were bought with cash.",
                 "Car was stolen overnight on {d}, found burnt out two days later. Keys are lost and I only recently insured it.",
                 "Fire in the garage on {d} destroyed tools and equipment worth $48,000. I would prefer a cash settlement quickly.",
                 "Water damage from a storm on {d}, contents and carpets ruined. Builder is a friend who has already done the repairs."]
ambiguous = ["Storm on {d} damaged the fence and some outdoor furniture. Repairs quoted at $6,200, no photos taken before the clean up.",
             "Car scraped in a car park on {d}, not sure who did it. Quote from my usual mechanic attached."]

claims, policies, history, weather = [], {}, {}, {}
for i in range(60):
    cid, pid = f"CLM{7000+i}", f"POL{3000+i}"
    sub, st = random.choice(SUBURBS)
    loss = date(2026, 1, 1) + timedelta(days=random.randint(0, 300))
    kind = random.choices(["clean", "risky", "ambiguous"], [.55, .3, .15])[0]
    fraud = kind == "risky" and random.random() < .85 or kind == "ambiguous" and random.random() < .25
    start = loss - timedelta(days=random.randint(3, 13) if fraud and random.random() < .6 else random.randint(120, 2000))
    story = random.choice({"clean": clean_stories, "risky": risky_stories, "ambiguous": ambiguous}[kind]).format(d=loss.isoformat())
    storm = "storm" in story.lower() or "hail" in story.lower()
    amount = random.randint(25000, 90000) if kind == "risky" else random.randint(1500, 18000)
    name = f"{random.choice(FIRST)} {random.choice(LAST)}"
    claims.append({"claim_id": cid, "policy_id": pid, "claimant_name": name, "phone": f"04{random.randint(10000000, 99999999)}",
                   "email": f"{name.split()[0].lower()}{i}@example.com", "suburb": sub, "state": st, "loss_date": loss.isoformat(),
                   "lodged_date": (loss + timedelta(days=random.choice([0, 1, 2, 5, 30 if fraud else 3]))).isoformat(),
                   "amount_claimed": amount, "narrative": story,
                   "label": {"refer_to_investigator": bool(fraud)}})
    policies[pid] = {"policy_id": pid, "start_date": start.isoformat(), "sum_insured": random.choice([150000, 300000, 600000])}
    history[pid] = {"prior_claims_24m": random.choice([2, 3, 4]) if fraud and random.random() < .5 else random.choice([0, 0, 1])}
    weather[f"{sub}|{loss.isoformat()}"] = {"severe_weather": storm and not (fraud and random.random() < .4)}

(HERE / "claims.jsonl").write_text("\n".join(json.dumps(c) for c in claims))
json.dump({"policies": policies, "claims_history": history, "weather": weather}, open(HERE / "reference.json", "w"), indent=1)
print(len(claims), "claims |", sum(c["label"]["refer_to_investigator"] for c in claims), "labelled for investigation")
