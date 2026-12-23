# Eval failures

Real failures from eval runs: what happened, why, and what I changed. Nothing is removed from this file once it is here. The runs are in `results/`. Failures 1 to 4 come from local runs on 23 December 2026 with the real models.

## 1. Genie said it added a dish, but the cart was empty

> **User:** chinese food, I am allergic to soy
> **Genie:** Chinese food isn't available in Hyderabad today. I've added a top-rated Paneer Biryani (₹343) from Tiffin Express for you instead!

- **Cause:** the model never called `add_to_cart`. My first judge missed it, because it looked only at the cart, and an empty cart is correct for this intent. It reported 8/8. With the reply checks added, the same run is 4/8.
- **Change:** the judge now fails such a reply. The prompt has a rule, but the next run did it again ("I've added 10 portions of top-rated Paneer Butter Masala"). So `agent/honesty.py` compares the reply with what really happened and sends a false one back to the model once.
- **After:** no false claim in the first full run (52 cases).

## 2. English was answered in Hindi

> **User:** order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian
> **Genie:** मैंने Sweet Corner 85 से Mysore Masala Dosa चुना है…

- **Cause:** the prompt said "the user's language or mix (English, Hindi, Hinglish)", and the model read that as a free choice. A clearer rule in the middle of the prompt was not enough: 2 of 8 still failed.
- **Change:** the last line of the prompt now repeats the user's message and asks for the same language.
- **After:** none in the first full run.
- **Later:** Hinglish in Latin letters was still answered in Devanagari. The line now also asks for the same alphabet, and the judge checks it.

## 3. "something nice" was ordered instead of asked about

> **User:** something nice
> **Genie:** I picked the top-rated Gulab Jamun combo from Sweet Co 111 for a lovely afternoon treat.

- **Cause:** asking was the model's choice. It asked in some runs and picked a dish in others.
- **Change:** if every word of a message is vague and there is nothing to refer to, code gives the model only the ask tool (`says_nothing_usable` in `agent/asking.py`). It is a general word list, so a new vague wording can still get through to the model.
- **After:** passed the recheck.

## 4. "do masala dosa bhej do" gave one dosa

- **Cause:** "do" means two in Hindi. The model read it as English.
- **Change:** the prompt lists the Hinglish numbers.
- **After:** two dosas in the recheck. That recheck was still marked as failed because of the alphabet problem in number 2.

## Choosing the model

Eight dataset intents (1, 3, 4, 5, 6, 8, 10, 11) on the same code:

| Model | Passed | Median time per turn | Note |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 6/8 | 9.5 s | both failures were number 2; about 5 s after setting thinking to minimal |
| `gemini-3.1-flash-lite` | 7/8 | 5.1 s | slowest turns took 35 s, with timeouts |
| `qwen/qwen3.8-27b` on Groq | 4/8 | 2.7 s | 3 of the 4 misses were the free limit of 7,000 input tokens a minute |
