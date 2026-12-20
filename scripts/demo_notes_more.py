# ruff: noqa: E501

"""More demo notes, so that a fresh database can be seeded with 100 to 150 of them and the button "Load more" works.

The first 25 notes are in demo_notes.py (written by hand). These ones were written with the help of a language model
(about 9 notes for each of 15 topics: travel, cooking, shopping, work, meetings, programming, books, fitness, money,
home, ideas, events, learning, culture, life) and checked by hand: no real person, no address, no secret.
The format is the same: the first line is the title, then an empty line and a paragraph or a list.
"""

NOTES_MORE = [
    """Hike prep checklist

- Check boots for holes
- Pack extra socks
- Bring 2L water
- Trail map screenshot
- Snacks: trail mix and fruit
- Check weather forecast""",
    """Tokyo food guide

Ramen shop in Shibuya: ¥1,200 bowl, extra chashu. Conveyor belt sushi at Tsukiji: 10 plates, best tuna. Convenience store on-the-go meals for late nights. Vending machines everywhere.""",
    """Weekend trip packing

Thursday night pack: 2 shirts, 1 pair jeans, toiletries. Leave room for souvenirs. Chargers and adapters in front pocket. Lock luggage with code 4321. Don't forget the camera battery.""",
    """City walking tips

Wear comfortable shoes, always. Buy a day pass for public transport. Keep phone offline to save battery. Stop at local bakeries for fresh pastries. Note down street names if getting lost.""",
    """Hike weather log

Summit reached at 2 PM. Temperature dropped 10 degrees since base. Clouds rolling in fast. Rain jacket essential. Trail conditions: muddy but manageable. Headlamp needed for descent.""",
    """Itinerary draft

Day 1: Arrive, check into hotel, sunset walk. Day 2: Museum morning, park afternoon. Day 3: Early hike, late departure. Buffer time built in for delays. Flexible plans preferred.""",
    """Budget tracking

Total spent: $840. Flights: $420. Hotel: $210 per night. Food: $50/day. Souvenirs: $100 remaining. ATM fees avoided by using partner banks.""",
    """Beach day essentials

Sunscreen SPF 50, reapplied every 2 hours. Hat and sunglasses. Reusable water bottle. Sandals for hot sand. Small first aid kit for shells cuts. Towel for drying off.""",
    """Jet lag survival

Stay hydrated on flight. Avoid caffeine 6 hours before bed. Set watch to destination time immediately. Light exposure upon arrival. Nap 20 minutes max. Melatonin helpful on first night.""",
    """Spice Rack Audit

Ran out of cumin last night while making tacos. Checked every jar; half-empty chili powder, old paprika. Need to restock before next week's meal prep. Found a forgotten jar of garam masala from 2021. Tossed it.""",
    """Monday Meal Plan

Monday: Leftover chicken Caesar salad for lunch. Dinner: Sheet pan salmon with broccoli and sweet potatoes. Prepped ingredients Sunday afternoon so I'm not tempted to order takeout after work. Keeps things simple.""",
    """Cast Iron Care

Seasoned the cast iron skillet last weekend using flaxseed oil. Applied thin coat, baked at 450°F for an hour. Now it's non-stick and ready for camping trips. Never wash with soap, just hot water and a brush.""",
    """Pasta Sunday

Made fresh pesto with basil from the garden, pine nuts, garlic, and parmesan. Tossed with homemade gnocchi. It took two hours but tasted worth it. Will freeze half the pesto for another week.""",
    """Fridge Organization

Leftovers in clear containers, labeled with dates using painter's tape. Raw meat on bottom shelf, ready-to-eat on top. Vegetable drawer organized by type. Makes finding things faster and reduces food waste significantly.""",
    """Quick Breakfast Ideas

- Greek yogurt with honey and granola
- Avocado toast with red pepper flakes
- Leftover veggie frittata slices
- Overnight oats prepped Sunday
- Peanut butter banana smoothie""",
    """Freezer Inventory

Found a bag of frozen dumplings at the back of the freezer. Date is faded. Threw out anything with freezer burn. Organized remaining items: chicken breasts, bread dough, mixed veggies. Need to use dumplings this week.""",
    """One Pan Wonder

Discovered a 30-minute chicken and vegetable roast. Chicken thighs, carrots, potatoes, and onions all on one sheet. Tossed with olive oil and rosemary. Minimal cleanup, maximum flavor. Saving this for busy Wednesdays.""",
    """Grocery List Habits

Always check pantry before shopping. Bought too many cans of beans last month. Now I write exact quantities needed for recipes. Sticks to list to avoid impulse buys of snacks I don't need.""",
    """Weekly grocery run

- Milk 2L, eggs dozen, chicken breast 500g, bread whole wheat, bananas bunch. Need to grab these before the weekend. Also on list: coffee beans and toilet paper.""",
    """Beach trip packing

Sunscreen SPF 50, reusable water bottle, flip-flops, beach towel, sunglasses. Packing these items for the Saturday trip to the coast. Forgot my hat last time so adding it now.""",
    """Apartment essentials

- Desk lamp, throw pillows (2), rug 8x10, curtain rods, wall hooks. Buying these this afternoon to finish setting up the new flat. Need to complete the living room setup.""",
    """Dinner party supplies

Red wine bottle, cheese platter, crackers, olives jar, dark chocolate. Shopping for the dinner party on Friday evening. Also need to buy some napkins and a tablecloth.""",
    """Winter coat shopping

Looking for a black wool coat size medium. Checking stores for warmth and style. Need it before the first snowfall expected next month.""",
    """Campout gear checklist

Tent, sleeping bag rated 20F, camping stove, headlamp, portable charger. Preparing for the weekend trip to the state park. Must remember to pack extra batteries.""",
    """Bookstore visit list

- Mystery novel, poetry collection, notebook, gel pen, coffee gift card. Browsing the new releases section this Saturday afternoon. Looking for a gift for my sister too.""",
    """Home office restock

Printer paper, sticky notes, blue pens, mousepad, desk organizer. Running low on supplies and need to restock before the end of the month. Also buying a new planner.""",
    """Gym bag essentials

Workout clothes, sneakers, protein bar, water towel, headphones. Packing these items for the morning session at the gym. Need to charge the headphones tonight.""",
    """Weekly task plan

Write and review 3 pull requests for the API before Friday. Finish updating the dashboard stats component. Lunch at the new taco place on 5th street.""",
    """Design retrospective

The sprint review felt rushed; stakeholders wanted more demo time. Need to allocate 15 mins at the start of next retro for quick user feedback. Coffee was cold.""",
    """Backend refactor ideas

Consider moving the validation logic into a separate service module. Swap the Redis cache TTL from 30min to 10min to reduce stale data. Test the new endpoint locally.""",
    """Feedback for Maya

Great job on the authentication flow last week. Suggest adding rate limiting to the login endpoint to prevent brute force attacks. Let's chat about it on Thursday.""",
    """Debugging session

Spent 2 hours fixing the null reference error in the user service. The issue was the missing null check on line 45. Deployed the fix to staging.""",
    """Meeting prep

Prepare slides for the Monday sync. Include the new chart showing API response times. Bring a banana for energy.""",
    """Code review notes

- Ensure all endpoints have proper error handling.
- Add unit tests for the new payment gateway.
- Remove the deprecated logger calls from the config file.""",
    """Personal reminder

Finish the technical documentation by Wednesday evening. Order sushi for dinner if working past 8 PM. Set an alarm for 9 AM tomorrow.""",
    """Idea for feature X

Propose a dark mode toggle for the admin panel. Use the existing CSS variables to switch themes. Quick win for user experience.""",
    """Team sync update

- Discussed Q3 roadmap delays
- Anna to finalize budget proposal by Friday
- Mike owns the client demo schedule
- Team agreed on hybrid work policy""",
    """1:1 with Jordan

Reviewed my project timeline and capacity. Agreed to reduce my workload by 20% starting next month. Jordan will cover my Thursday client calls. Next check-in: Oct 15.""",
    """Project kickoff meeting

- Goal: Launch new feature by Dec 15
- Sarah owns QA testing, Leo owns backend
- Budget approved: $15,000
- Next steps: design mockups by Oct 5""",
    """Client feedback session

Client loves the interface but wants more customization options. Deadline extended to Nov 1. I will draft the specification document and send it by Tuesday.""",
    """Status report prep

- Completed: 80% of milestones
- Pending: marketing assets
- Owner: Jenna
- Deadline for report: end of day Thursday""",
    """Retrospective notes

- What went well: strong communication
- What to improve: meeting length
- Action: set 30-min timer for future standups
- Owner: me to enforce timing""",
    """Budget review meeting

Discussed Q4 spending. Found $2,000 savings opportunity. Anna to negotiate new vendor contract. Decision: reallocate funds to training budget.""",
    """Hiring committee talk

Shortlisted 3 candidates for the developer role. Test assignments sent out. Decision deadline: Oct 20. All panel members agreed on interview structure.""",
    """Remote work policy

Team discussed flexible hours. Compromise: core hours 10am-3pm, rest flexible. Policy to be updated in handbook by next Monday. No changes to Friday meetings.""",
    """Python variable scope

While debugging a script yesterday, I realized local variables inside functions don't leak. My laptop is on the desk, coffee cooling nearby. This saves me from accidentally overwriting global state when refactoring old code.""",
    """SQL join types

Spent twenty minutes yesterday sketching Venn diagrams on a napkin to remember LEFT vs INNER joins. The cafeteria was busy, but the cheese sandwich was good. Now I just picture the overlap to get the right rows instantly.""",
    """Docker container cleanup

Ran 'docker system prune' this morning to free up disk space. The build cache was 8 gigabytes! My IDE is running smoother now. It felt like clearing out old junk from the garage.""",
    """Git branch strategy

Decided to squash all feature commits before merging to main. It keeps the history clean and linear. I usually do this on the train commute, looking out the window at the city passing by.""",
    """Unit test assertion

Wrote my first assertAlmostEqual test for a math function today. The tolerance parameter is tricky! I ate a bagel while staring at the failing output. Now I know to check decimal places carefully.""",
    """HTTP status codes

Quick reminder: 404 means Not Found, 500 means Server Error. I mixed these up during the API test yesterday. The response body was empty, which made debugging harder. Check the status first!""",
    """Linux file permissions

Just changed file permissions with chmod 755. The terminal prompt changed color, which was satisfying. I was in the /etc folder, managing system configs. No more 'permission denied' errors for the web server.""",
    """Python list comprehension

Converted a for-loop into a list comprehension today. It fits on one line! I was sitting at the kitchen table, listening to music. The code reads much cleaner now, like a sentence instead of a paragraph.""",
    """SQL index performance

Added an index to the users table and query time dropped from 2 seconds to 0.02. The database felt snappier immediately. I grabbed an apple from the fruit bowl right after committing the change.""",
    """Reading 2023 goals

Aim to read 12 books this year. Finished 'The Midnight Library' in March. Planning to start 'The Overstory' next. Want more non-fiction about urban gardening. Tracking progress on a spreadsheet.""",
    """Book club discussion

Met with the club last Tuesday. Everyone loved the ending of the mystery novel. Felt the pacing was slow in the middle. Looking forward to next month's pick: a poetry collection. Brought homemade banana bread.""",
    """Quote journal entry

- "The only thing we have to fear is fear itself." - remembered this while walking the dog. Felt silly quoting FDR, but it calmed my anxiety. Wrote it in the margins of my current read. Hope to reflect on it during stressful days.""",
    """Library hold request

Requested 'The Seven Moons of Maalika Rahman' from the downtown branch. Should be ready by Friday. Also reserved a copy of the new biography about the chef. Love supporting local libraries. Will pick up after work.""",
    """Reading slump help

Can't focus on the current book. Put it down for three days. Read a short story collection instead to reset. Ate chocolate chip cookies while reading. Feeling more motivated to pick up the novel tonight.""",
    """Favorite bookstore find

Found a first edition copy of a classic at the used shop. Paid $8 for it. The cover is worn but the pages are pristine. Favorite spot is the café in the back. Drinking coffee while reading feels like a ritual.""",
    """Article annotation

Read an article about sustainable reading habits. Noted the tip about using a bookmark instead of folding pages. Highlighted the part about donating finished books. Reminded myself to gift the old textbooks.""",
    """Book vs movie thoughts

Just watched the adaptation. It left out my favorite character scene. The acting was great, but the book had more internal monologue. Still love seeing stories come to life. Might re-read the book to compare details.""",
    """To-read pile update

- 'Project Hail Mary' by Andy Weir
- 'Klara and the Sun' by Kazuo Ishiguro
- 'The Creative Act' by Rick Rubin
- A memoir recommended by a friend
Feeling overwhelmed but excited for the stack.""",
    """Morning run schedule

- Tuesday: 5K run at 6:30 AM, park loop
- Thursday: Interval training, 4x400m
- Saturday: Long run, 8 miles, route via lake""",
    """Upper body workout

- Bench press: 3 sets of 8 reps at 185 lbs
- Pull-ups: 3 sets to failure
- Dumbbell rows: 3 sets of 12 reps each arm""",
    """Hydration and nutrition

- Drink 3 liters of water daily
- Post-workout smoothie: banana, spinach, protein powder
- Lunch: grilled chicken salad with quinoa""",
    """Sleep hygiene routine

- Lights out by 10:30 PM
- No phone screen 30 minutes before bed
- Read 10 pages of a book to wind down""",
    """Knee health check

- Ice knee for 15 minutes after runs
- Wear compression sleeve during gym sessions
- Schedule physio appointment if pain persists""",
    """Weekly rest day plan

- Complete rest or gentle walk only
- Meal prep healthy meals for the week
- Stretch major muscle groups for 20 minutes""",
    """Heart rate monitoring

- Target zone: 140-160 bpm during cardio
- Resting heart rate: 58 bpm this morning
- Check monitor after each workout session""",
    """Yoga flexibility session

- Sun salutations: 5 rounds
- Hold downward dog for 30 seconds
- Focus on hamstring stretch for 2 minutes each leg""",
    """Doctor follow-up reminder

- Blood work scheduled for Friday morning
- Discuss shoulder injury with Dr. Evans
- Bring workout log to appointment""",
    """Weekly Budget Check

Reviewed my spending categories this morning. I tracked coffee and takeout separately. Spent $45 on dining out, which is over my $35 weekly limit. Planned to cook lentil soup for dinner instead of ordering tonight. Need to adjust next week's grocery budget to compensate.""",
    """Cancel Unused Subscriptions

- Netflix: Keep active until renewal date
- Spotify Premium: Cancel effective immediately
- Monthly gym membership: Not using
- Amazon Prime: Use free trial end date
Saved $28 this month by cutting these services. Will reassess in three months.""",
    """Emergency Fund Goal

Aim to save $500 by end of quarter. Transferred $75 from this paycheck. Current balance: $320. Will automate $50 transfers from every paycheck until goal reached. Small steps add up fast.""",
    """Tax Document Organizer

Gathered W-2 from main job and 1099 from side gig. Kept receipts for home office supplies in a folder. Missing some childcare expense forms. Planning to drop off at accountant on Tuesday before the deadline.""",
    """Quarterly Bill Review

- Rent: Due 1st of month, auto-pay set
- Car insurance: Pay annually in January for discount
- Internet bill: Check for speed upgrades
- Phone plan: Review data usage next week
All fixed expenses accounted for in monthly total.""",
    """Savings Account Transfer

Moved $200 from checking to high-yield savings today. Interest rate is 4.5% APY. Goal is building down payment fund for car. Will not touch this money unless emergency occurs. Balance now at $1,850.""",
    """Credit Card Payment

Paying off balance before statement closes to avoid interest. Current balance: $890. Minimum payment due on 15th. Using rewards points for travel credit later this year. Keeping utilization under 30%.""",
    """Gift Budget Planning

Set $50 limit for holiday gifts this year. Started a separate envelope for cash. Handmade gifts preferred for close friends. Still need to buy for two coworkers. Tracking expenses in spreadsheet to stay on budget.""",
    """Debt Payoff Tracker

Credit card APR is 22%. Paying minimum on card B, extra $100 on card A each month. Card A balance down to $1,200 from $1,500. Celebrating small wins keeps me motivated. Goal is debt-free by summer.""",
    """Grocery price log

Tracked items from last week's supermarket trip: 1kg pasta $3.49, 2L milk $2.89, 12 eggs $4.19, chicken breast 500g $7.50. Compared to previous shop, total cost 15% higher. Will note brands for future reference. Coffee beans 250g $12.00 ran out.""",
    """Plant watering chart

- Pothos: watered Monday, next due Saturday
- Snake plant: soil dry, watered today
- Monstera: leaves yellowing, reduce frequency
- Succulents: misted lightly, no water needed
Scheduled reminder for next Sunday evening.""",
    """Pending repairs list

1. Bathroom tap leaks, needs washer replacement - hardware store trip planned
2. Living room lamp switch faulty, electrician quote pending
3. Kitchen sink drain slow, tried plunger, may need plumber
4. Door hinge squeaks, WD-40 applied but temporary
Estimated cost total under $100 if DIY.""",
    """Weekly cleaning schedule

Monday: bathrooms (toilet, sink, mirror)
Tuesday: vacuum living room and bedroom
Wednesday: kitchen counter and floor
Thursday: dust shelves and fans
Friday: laundry and change bed linens
Weekend: deep clean fridge, oven wipe down.""",
    """Move box inventory

Box A: kitchen utensils (spatulas, ladles, measuring cups). Box B: books (fiction shelf, 12 volumes). Box C: winter clothes (sweaters, scarves). Sealed and labeled. Stored in hallway closet. Need to unpack kitchen items first for tonight's dinner.""",
    """Apartment inventory check

counted items after last move: 3 dining chairs, 1 coffee table, 2 nightstands. Missing: one throw pillow from couch. Found: extra set of sheets in linen closet. Noted serial numbers on electronics for insurance purposes. Total room count: 2 bedrooms, 1 living area.""",
    """Recycling calendar

Paper recycling: every other Wednesday. Glass and metal: first Saturday of month. Hazardous waste drop-off: Saturday 9am-1pm at community center. Rinse containers before bin. Next pickup date marked on calendar: March 15th.""",
    """Toolbox essentials

Screwdriver set (flat and Phillips), hammer, adjustable wrench, tape measure, utility knife. Batteries (AA and AAA) stored separately. Painter's tape and spackle for wall repairs. Currently missing: one drill bit, will purchase on next hardware run.""",
    """Trash and recycling run

Bins taken out Monday evening. Green bin for compostable food scraps. Blue bin for paper and plastics. Wait for collection truck Tuesday morning. Placed bins at curb by 7am. Checked for missed pickup last week, reported to city services.""",
    """DIY Phone Stand

Old wood + screws + old t-shirt fabric. Cut and drill wood to fit phone angle. Sew fabric into pocket to hold cables. Weekend project with basic tools. Might need a drill bit for metal screws.""",
    """Local Farmers Market

Saturday morning at the downtown plaza. Look for heirloom tomatoes and fresh honey. Plan to buy a dozen eggs and a jar of jam. Coffee stand looks promising for a mid-visit treat.""",
    """Custom Playlist Exchange

Share 5-song playlists with friends via text. Theme: 'Road Trip', 'Rainy Day', 'Work Focus'. Ask for their top 3 feels. Goal: discover 3 new artists by Sunday. Already made the 'Morning Coffee' mix.""",
    """Weekend Cooking Experiment

Try making sourdough bread from starter. Need to feed it Friday night. Bake Saturday afternoon. Smells like home and fresh yeast. Will serve with olive oil and sea salt for dinner.""",
    """Plant Propagation Hack

Take cuttings from the pothos vine. Place in water jars on the windowsill. Label each jar with a sticky note. Roots should appear in 2 weeks. Goal: fill the empty corners of the living room.""",
    """DIY Photo Organizing

Sort through 2023 phone photos this weekend. Create folders by month and event. Delete blurs and duplicates. Aim to finish 500 photos in 2 hours. Will print the best 10 for a new album.""",
    """Quick Home Spa Night

Draw a bath with Epsom salts and lavender oil. Read a paperback magazine. No screens allowed. Goal: unwind for 1 hour before bed. Might add a face mask while soaking.""",
    """Neighborhood Walk Route

Map a 3-mile loop passing the library and the riverfront. Take photos of interesting architecture. Stop at the corner bakery for a croissant. Good weather forecast for Sunday afternoon.""",
    """Learn a Magic Trick

Watch 3 YouTube tutorials on card shuffling. Practice the 'find the card' trick tonight. Perform for roommates on Saturday. Need a deck of cards and a flat surface. Hoping to impress with sleight of hand.""",
    """Birthday plans

Finalizing the guest list for my birthday dinner next Saturday. I'm thinking of keeping it intimate with 8 close friends. The venue is that Italian spot on 4th street I love. I need to confirm the reservation and maybe organize a small cake.""",
    """Dinner with friends

Planning the monthly dinner with the guys. We usually rotate houses, but this time I volunteered my place. I need to buy burgers, chips, and beer. I also should remember to set out the board games for after dinner.""",
    """Wedding guest

RSVPing for the college friend's wedding in October. The ceremony is in the afternoon, so I need a semi-formal outfit. The reception has an open bar, which is a plus. I'm also trying to figure out travel arrangements and hotel booking.""",
    """Party checklist

Prepping for the neighborhood block party this Sunday. Items on my list: buy ice for the cooler, grab charcoal for the grill, and pick up extra napkins. I also need to charge my phone battery pack in case I need to coordinate with neighbors.""",
    """Anniversary dinner

Looking forward to our 5th anniversary next month. I want to book that restaurant we went to on our first date. It has the great outdoor seating. I'll check availability for a Friday night and maybe order a bottle of wine in advance.""",
    """Concert tickets

Checking if the tickets for the city concert next Friday are still valid. I have them saved in my email, but I want to print them out just in case. The venue is the downtown arena. I need to remember to arrange a ride share for after the show.""",
    """Baby shower

Attending a baby shower for a coworker next Thursday. I bought a onesie and a small rattle as a gift. The event is at a local cafe. I need to RSVP yes and maybe grab a card on my way there.""",
    """Family reunion

Planning the details for the summer family reunion in the park. I'm in charge of the potato salad this year. I need to buy 5 lbs of potatoes and a big jar of mayo. I also should remember to invite everyone to bring a dish to share.""",
    """German verbs today

Conjugated 'kaufen' in past tense. Studied three new irregular verbs with their stem changes. Did 15 fill-in-the-blank exercises on my commute. Reviewed the difference between 'machen' and 'tun' during lunch break.""",
    """Vocabulary flashcards

- Reviewed 50 cards this morning. Words: 'der Apfel', 'das Brot', 'die Milch'. Organized them into 'food' and 'household' piles. Need to sort the remaining 30 cards tomorrow before the grocery run.""",
    """Study schedule update

Monday: Grammar worksheet on cases. Wednesday: 2-hour video lecture on subjunctive II. Friday: Practice test with timer. Weekend off to reset. Sticking to the 45-minute blocks with 10-minute breaks works best for retention.""",
    """Prepositions practice

Memorized 'aus', 'von', 'für' contractions. Created sentences with 'aus dem' and 'ins'. Spent 20 minutes writing a diary entry about breakfast. Struggling with the dative case endings, will review them again tonight.""",
    """Exam week plan

Start reviewing past papers on the 15th. Focus on listening comprehension first. Schedule oral practice with a friend for the 18th. Memorize 20 new idioms by the weekend. The test covers chapters 1-6 only, so I can skip the advanced topics.""",
    """Grammar rule checklist

- Nominative vs Accusative: who vs whom. - Separable verbs: list and examples. - Plural forms: weak, strong, mixed. Checked off 8 rules so far. Need to master the verb second position rule before the quiz on Thursday.""",
    """Vocabulary theme: travel

Learned 'der Koffer', 'der Flug', 'der Bahnhof'. Practiced booking a train ticket in German. Ate a pretzel while reviewing words at the café. Feeling more confident navigating a station now, but need to memorize the umlauts.""",
    """Mistake log entry

Mixed up 'seit' and 'seitdem' again. Confused 'werden' with 'wird'. Wrote the correct sentences five times to fix the habit. Reviewing this log before bed helps me remember the differences better than rereading the textbook.""",
    """Course progress tracker

Completed 12 lessons out of 20. Mastered basic sentence structure. Still struggling with the perfect tense formation. Plan to finish the remaining lessons by next Tuesday. Feeling proud of the consistent daily 30-minute streak.""",
    """Cult classic discovery

Found a 90s indie film on streaming tonight. It stars a bunch of unknown actors in a small town setting. The vibe is very moody, almost like a fever dream. I love how it captures that specific era of cinema where weirdness was celebrated over polish.""",
    """Retro gaming session

Spent 3 hours last Saturday playing a pixel art RPG. I’m currently stuck on a boss fight that requires precise timing. The soundtrack is chiptune style and really hits the nostalgia spot. Definitely worth the grind for the story conclusion.""",
    """Podcast deep dive

Started a new true crime podcast episode during my commute. The host interviews the sister of the missing person case. It’s fascinating how detail-oriented the reporting is. I’ve added two other similar shows to my queue for later.""",
    """Music playlist update

Added a folk album to my daily rotation. It features acoustic guitar and soft vocals. Perfect for rainy days or just relaxing on the couch. I’ve been humming the main chorus all afternoon while cooking dinner.""",
    """Series binge wrap-up

Finished watching the final season of the sci-fi series last night. The ending was ambiguous, leaving a lot of questions unanswered. I enjoyed the character development over the years, even if the plot got a bit convoluted toward the end.""",
    """Indie game review

Just completed a short indie adventure game. It only took about 2 hours to finish, but the art style is gorgeous. The gameplay was simple, focusing more on exploration and atmosphere. A great palate cleanser between bigger releases.""",
    """Concert memories

Looking at old photos from the local gig I attended last month. The band played an acoustic set that was surprisingly intimate. It was a small venue, maybe 50 people max, but the energy was electric. Definitely planning to check out more local acts.""",
    """Book to screen adaptation

Watched the movie adaptation of the popular book series. Visually it’s stunning, but they cut out so much of the inner monologue. I much prefer reading the books for the depth, but the film stands on its own as a decent popcorn movie.""",
    """Obscure band find

Discovered a band from the 2000s that I missed the first time around. Their genre is a mix of electronic and pop. I’ve been playing their tracks on repeat while working. The singer has a really unique voice that sticks in your head.""",
    """Monthly goals

- Learn basic Spanish greetings using Duolingo for 15 minutes daily
- Meal prep lunches for work on Sunday evenings
- Finish the pending home repair quote by the 15th
- Schedule the dentist appointment I've been avoiding""",
    """Gratitude list

Sipped perfectly brewed coffee this morning while the sun rose. Got a unexpected text from an old friend. The weather was mild enough to walk the dog without a jacket. Finished a satisfying chapter before bed.""",
    """Small decision

Decided to buy the grey sweater instead of the black one today. The fabric feels softer and the color matches my existing clothes better. Spent 45 minutes comparing options online, but feel good about the choice after trying it on.""",
    """Life reflection

Looking back, moving to the city five years ago felt like the right risk. The commute is long some days, but the job variety keeps things interesting. I'm proud of how I've grown comfortable being alone in crowded spaces.""",
    """Weekly menu

- Monday: Leftover chili from weekend
- Tuesday: Quick pasta with garlic and spinach
- Wednesday: Takeout sushi as a treat
- Thursday: Roast chicken and vegetables
- Friday: Homemade pizza experimenting with different cheeses""",
    """Budget check

Tracked spending this week and came in under the $300 limit for non-essentials. The biggest expense was the new pair of work shoes. Saved the difference toward the weekend trip fund. Feeling more in control of the finances.""",
    """Sunday reset

Woke up at 8 AM, made the bed, and watered the indoor plants. Did a 20-minute tidy of the living room. Sat outside on the porch with tea for 30 minutes before starting the week. Felt refreshed and ready.""",
    """Evening wind-down

Put phone on do not disturb at 9 PM. Read 10 pages of the current book instead of scrolling. Set out clothes for tomorrow so morning is smoother. Drank chamomile tea to signal the body it's time to rest.""",
]
