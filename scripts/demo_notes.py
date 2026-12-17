# ruff: noqa: E501

"""Texts for the demo: notes that look like the notes of a real person.

The first line of a note is its title (the browser shows it in the list), then an empty line and a
paragraph or a list. NOTES[0] is the note about a trip in 2025: the assistant is asked about it in
the demo, so the seed always includes it.
"""

NOTES = [
    """Lisbon trip, June 2025

We flew to Lisbon on the 12th and stayed five nights in Alfama, a small flat with a view of the river. The best day was the tram 28 ride up to the castle, followed by pastéis de nata in a tiny bakery nobody else seemed to know. Sintra was too crowded, next time I would go on a weekday morning. Remember: book the Belém tower tickets online, the queue was an hour long.""",
    """Hiking weekend in the Harz, September 2025

Two days, about 40 km in total. Day one: Torfhaus to the Brocken, foggy at the top but the steam train was worth the photos. Day two: down through the Ilse valley. Packed too much food, too little water. Bring a rain jacket even when the forecast says sunshine, and book the hut in advance.""",
    """Shopping list

- oat milk
- spinach and cherry tomatoes
- pasta (the thick one)
- coffee beans, 500 g
- dish soap
- batteries for the kitchen scale
- birthday card for Anna""",
    """To do this week

- send the invoice to the print shop
- renew the library card
- call the dentist and move the appointment to Thursday
- water the plants on Wednesday
- reply to Max about the climbing evening
- finish the chapter about indexes""",
    """Team meeting, Monday

We agreed to ship the new onboarding screen before the end of the month. Jonas takes the backend part, Lena the design review, I write the release notes. Open question: do we keep the old login for one more release? Decision on Thursday. The next meeting is moved to 10:30.""",
    """Docker networking, short notes

Containers on the same user-defined network find each other by service name. A network marked internal has no route to the outside world, which is a cheap way to keep a database away from the internet. Publish only the ports that really need to be reachable, and bind them to 127.0.0.1 when only the host should connect.""",
    """Percentiles in one paragraph

The average hides slow requests. p50 is the typical one, p95 means 95 of 100 requests were faster, p99 shows the tail that annoys real users. Never average percentiles of different routes: look at each route on its own.""",
    """Pasta with lemon and spinach

Boil 250 g of pasta. Meanwhile fry a sliced garlic clove in olive oil, add a big handful of spinach and the zest of one lemon. Mix with the pasta and a splash of the cooking water, finish with parmesan and black pepper. Ready in 15 minutes, good for a tired evening.""",
    """Reading list

- The Pragmatic Programmer, second half
- Designing Data-Intensive Applications, chapter 7 on transactions
- a book about sleep that Anna recommended
- something light for the train to Hamburg""",
    """Idea for the weekend project

A tiny habit tracker: one screen, one list, a green dot for every day. No accounts, no sync, only a file. Start with the data model, then the list, and only then the colours. Time box: two evenings, no more.""",
    """Packing list, long weekend

Passport, charger, headphones, one warm sweater, running shoes, toothbrush, a book, the small camera, sunscreen, cash in small notes. Check the train times the evening before and print the tickets as a backup.""",
    """Birthday plan for Anna

Dinner for six on Saturday at 19:00. Cake from the bakery on the corner (order by Thursday), balloons, the playlist from last year. Ask Tom to bring the extra chairs. Gift: the ceramic cup set she liked in the market.""",
    """Gym routine

Monday: legs and core. Wednesday: pull day with rows and pull-ups. Friday: push day. Sunday: a slow run for 30 minutes. If a week goes badly, do at least two sessions and do not try to catch up.""",
    """Things I learned about PostgreSQL indexes

An index speeds up reads and slows down writes a little. Put the column you filter by first. A partial index on rows that are not deleted is smaller and often enough. Look at the query plan before adding anything, and remove indexes nobody uses.""",
    """Gift ideas

For Mom: a silk scarf or a day at the thermal spa. For Tom: the new hiking socks he keeps talking about. For Lena: a good notebook and a fountain pen. For myself: nothing, I have too many things already.""",
    """Move to the new flat

Boxes from the supermarket are free on Fridays. Cancel the old internet contract one month before, ask the landlord for the handover protocol, take photos of every wall. Order the sofa now: delivery takes six weeks.""",
    """German vocabulary of the week

die Besprechung (meeting), der Termin (appointment), verschieben (to move something), die Rechnung (invoice), vereinbaren (to arrange). Try to use each word in one real sentence before Friday.""",
    """Weekly review

Finished: the budget table, the call with the landlord, two chapters. Slipped: the gym on Wednesday. Next week: one big thing only, the application for the course. Everything else is optional.""",
    """Movie night list

Something quiet and funny for Friday, a thriller for Saturday, and an old favourite for the rainy Sunday. Ask Max what he has not seen yet. Popcorn is mandatory.""",
    """Budget notes

Rent and utilities take about half of the income, food a fifth. The subscriptions add up to more than I thought: cancel the two I did not open this month. Put a fixed amount aside on the first day of the month, before anything else.""",
    """Garden plan, spring

Tomatoes need the sunniest corner, herbs go next to the kitchen window, and the beans can climb the old fence. Buy soil and seeds in March, plant after the last frost. Water in the morning, not in the evening.""",
    """Interview preparation

Prepare three short stories: a problem I solved, a mistake I fixed, something I built from scratch. Repeat the main numbers of my last project. Ask about the team, the on-call rotation and how they review code.""",
    """Car service reminder

Oil change and winter tyres in November, the big inspection in spring. The garage on the main street is cheaper than the dealer and open until 18:00. Keep the receipts in the green folder.""",
    """Book notes: how to focus

One main task per day, written down in the morning. Notifications off for the first two hours. A short walk instead of a third coffee. The last point I want to try: no phone in the bedroom.""",
    """Ideas for a small dinner party

Starter: a cold soup. Main: baked fish with potatoes and lemon. Dessert: berries with cream. Candles, not the big light. Ask in advance about allergies, and keep one vegetarian option ready.""",
]

# Lines that a bot adds to a note it has already created: a note is a living thing
UPDATES = [
    "Update: done.",
    "Update: moved to next week.",
    "Update: asked Anna, waiting for her answer.",
    "Update: still open, needs one more hour.",
    "Update: changed my mind, will do it on Saturday.",
    "Update: found a cheaper option.",
    "Update: forgot about this one, back on the list.",
]
