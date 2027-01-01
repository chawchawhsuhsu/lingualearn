"""Curated A1-B1 content (vocabulary, grammar, questions, tutors). Original educational text."""

# (word, definition, example sentence, level, topic, object_class)
VOCAB = [
    # ---------------- A1 ----------------
    ("book", "A set of printed pages that you read.", "I read a book every night.", "A1", "Everyday objects", "book"),
    ("bottle", "A container for drinks, usually made of plastic or glass.", "She drinks water from a bottle.", "A1", "Everyday objects", "bottle"),
    ("chair", "A seat for one person, usually with four legs and a back.", "Please sit on the chair.", "A1", "Everyday objects", "chair"),
    ("phone", "A small device you use to call people and send messages.", "My phone is on the table.", "A1", "Everyday objects", "cell phone"),
    ("laptop", "A portable computer that you can use anywhere.", "He works on his laptop at the library.", "A1", "Everyday objects", "laptop"),
    ("cup", "A small container with a handle for hot drinks like tea.", "I would like a cup of tea.", "A1", "Everyday objects", "cup"),
    ("backpack", "A bag that you carry on your back.", "My backpack is full of books.", "A1", "Everyday objects", "backpack"),
    ("clock", "A thing on a wall or table that shows the time.", "The clock says nine o'clock.", "A1", "Everyday objects", "clock"),
    ("table", "A piece of furniture with a flat top and legs.", "We eat dinner at the table.", "A1", "Home and town", ""),
    ("window", "An opening in a wall that lets in light and air.", "Please open the window.", "A1", "Home and town", ""),
    ("house", "A building where a family lives.", "They live in a big house.", "A1", "Home and town", ""),
    ("bus", "A large vehicle that carries many people on the road.", "I take the bus to school.", "A1", "Home and town", ""),
    ("apple", "A round fruit that is red, green or yellow.", "She eats an apple for lunch.", "A1", "Home and town", ""),
    ("water", "A clear liquid that people drink.", "Can I have some water, please?", "A1", "Home and town", ""),
    ("family", "Parents, children and other close relatives.", "My family has dinner together.", "A1", "Home and town", ""),
    ("teacher", "A person who helps students learn at school.", "The teacher writes on the board.", "A1", "Home and town", ""),
    # ---------------- A2 ----------------
    ("ticket", "A piece of paper or a card that lets you travel or enter a place.", "I bought a ticket for the train.", "A2", "Travel", ""),
    ("airport", "A place where planes arrive and leave.", "We arrived at the airport early.", "A2", "Travel", ""),
    ("suitcase", "A large bag with a handle for carrying clothes when you travel.", "Her suitcase is very heavy.", "A2", "Travel", ""),
    ("holiday", "A time when you do not work and you travel or rest.", "We are going on holiday in July.", "A2", "Travel", ""),
    ("weather", "The conditions outside, such as sun, rain or wind.", "The weather is cold today.", "A2", "Travel", ""),
    ("breakfast", "The first meal of the day.", "I have eggs for breakfast.", "A2", "Daily life", ""),
    ("vegetable", "A plant that you eat, such as a carrot or a potato.", "A carrot is a vegetable.", "A2", "Daily life", ""),
    ("neighbour", "A person who lives near you.", "My neighbour has a friendly dog.", "A2", "Daily life", ""),
    ("kitchen", "The room where you cook food.", "She is cooking in the kitchen.", "A2", "Daily life", ""),
    ("shopping", "Buying things in shops.", "We go shopping on Saturdays.", "A2", "Daily life", ""),
    ("comfortable", "Giving you a feeling of rest, without pain or worry.", "This sofa is very comfortable.", "A2", "Daily life", ""),
    ("hospital", "A place where doctors and nurses care for sick people.", "He stayed in hospital for two days.", "A2", "Health and social", ""),
    ("headache", "A pain in your head.", "I have a headache, so I need to rest.", "A2", "Health and social", ""),
    ("invite", "To ask someone to come to an event.", "I want to invite you to my party.", "A2", "Health and social", ""),
    ("borrow", "To take something from someone and give it back later.", "Can I borrow your pen?", "A2", "Health and social", ""),
    ("appointment", "An arranged time to see someone, such as a doctor.", "I have an appointment at ten o'clock.", "A2", "Health and social", ""),
    # ---------------- B1 ----------------
    ("experience", "Knowledge or skill that you get from doing something.", "She has five years of experience in teaching.", "B1", "Work and study", ""),
    ("deadline", "The latest time by which something must be finished.", "The deadline for the report is Friday.", "B1", "Work and study", ""),
    ("apply", "To ask formally for a job or a place at a school.", "He decided to apply for the job.", "B1", "Work and study", ""),
    ("schedule", "A plan that shows when things will happen.", "My schedule is very busy this week.", "B1", "Work and study", ""),
    ("responsible", "Having the duty to take care of something or someone.", "She is responsible for the new students.", "B1", "Work and study", ""),
    ("opportunity", "A chance to do something good.", "This job is a great opportunity.", "B1", "Work and study", ""),
    ("available", "Free to do something, or able to be used.", "Are you available on Monday?", "B1", "Work and study", ""),
    ("improve", "To become better, or to make something better.", "I practise every day to improve my English.", "B1", "Ideas and opinions", ""),
    ("environment", "The natural world around us, including air, water and land.", "We should protect the environment.", "B1", "Ideas and opinions", ""),
    ("recommend", "To suggest that something is good or useful.", "Can you recommend a good restaurant?", "B1", "Ideas and opinions", ""),
    ("appreciate", "To be thankful for something.", "I really appreciate your help.", "B1", "Ideas and opinions", ""),
    ("achieve", "To succeed in doing something after trying hard.", "She worked hard to achieve her goal.", "B1", "Ideas and opinions", ""),
    ("confident", "Feeling sure about yourself and your abilities.", "He feels confident before the exam.", "B1", "Ideas and opinions", ""),
    ("advantage", "Something that helps you to be more successful.", "Speaking two languages is an advantage.", "B1", "Ideas and opinions", ""),
    ("compare", "To look at things to see how they are the same or different.", "Let's compare the two prices.", "B1", "Ideas and opinions", ""),
    ("necessary", "Needed; something you must have.", "A visa is necessary for this trip.", "B1", "Ideas and opinions", ""),
]

# (title, level, category, explanation, examples separated by '|')
GRAMMAR = [
    ("To be (am, is, are)", "A1", "Verbs",
     "Use **am** with *I*, **is** with *he / she / it* and **are** with *you / we / they*. "
     "Make a negative with **not** (is not / isn't). For questions, put the verb before the subject.",
     "I am a student.|She is from Spain.|They are not at home.|Are you ready?"),
    ("Present simple", "A1", "Verbs",
     "Use the present simple for habits, routines and facts. Add **-s / -es** for he / she / it. "
     "Use **do / does + base verb** for questions and negatives.",
     "He plays football on Sundays.|She doesn't like coffee.|Do you live near here?|The sun rises in the east."),
    ("There is / There are", "A1", "Structures",
     "Use **there is** with singular or uncountable nouns and **there are** with plural nouns. "
     "Questions: *Is there ...? / Are there ...?*",
     "There is a park near my house.|There are three chairs in the room.|Is there a bank near here?"),
    ("Articles (a, an, the)", "A1", "Nouns",
     "Use **a** before a consonant sound, **an** before a vowel sound, and **the** for something specific "
     "that both people know.",
     "I bought a new phone.|She has an umbrella.|Please close the door."),
    ("Past simple", "A2", "Verbs",
     "Use the past simple for finished actions. Regular verbs add **-ed**; irregular verbs change "
     "(go -> went). Use **did + base verb** for negatives and questions.",
     "Yesterday I went to the market.|She did not call me.|Did you see the film?|We watched TV."),
    ("Comparatives and superlatives", "A2", "Adjectives",
     "Short adjectives: **-er / -est** (cheap, cheaper, cheapest). Long adjectives: **more / most** "
     "(more interesting, most interesting). Use **than** to compare two things.",
     "This bag is cheaper than that one.|She is the smartest student.|This book is more interesting than the film."),
    ("Prepositions of time and place", "A2", "Prepositions",
     "Time: **at** + clock time, **on** + days and dates, **in** + months, years and seasons. "
     "Place: **at** a point, **in** an enclosed space, **on** a surface.",
     "The lesson starts at 9 o'clock.|My birthday is in June.|We have a meeting on Monday.|The cat is on the sofa."),
    ("Countable and uncountable nouns", "A2", "Nouns",
     "Countable nouns can be counted (one apple, two apples). Uncountable nouns cannot (water, rice, advice). "
     "Use **many** with countable and **much** with uncountable nouns. Use **some** in positive sentences "
     "and **any** in negatives and questions.",
     "How much water do you drink?|There aren't any apples left.|How many students are in your class?"),
    ("Present perfect", "B1", "Verbs",
     "Use **have / has + past participle** for life experiences, recent changes and situations that continue "
     "until now. Common words: *ever, never, already, yet, for, since*.",
     "I have never been to Japan.|She has lived here since 2020.|We have just finished lunch."),
    ("Modal verbs (must, should, have to)", "B1", "Verbs",
     "**Must / have to** express obligation. **Mustn't** means it is forbidden. **Don't have to** means it is "
     "not necessary. **Should** gives advice.",
     "You must wear a seatbelt.|You should go to bed early.|You don't have to pay; it is free."),
    ("First conditional", "B1", "Structures",
     "Use **if + present simple, will + base verb** for real possibilities in the future.",
     "If it rains, we will stay at home.|If you study hard, you will pass.|She will call you if she has time."),
]

# per grammar topic: (question, type, options, answer ('|' separates accepted alternatives), explanation)
GRAMMAR_Q = {
    "To be (am, is, are)": [
        ("She ___ from Brazil.", "mcq", ["is", "am", "are", "be"], "is", "Use 'is' with she / he / it."),
        ("___ you a teacher?", "mcq", ["Are", "Is", "Am", "Do"], "Are", "Use 'are' with you."),
        ("They ___ at home now.", "fill", [], "are", "Use 'are' with they."),
        ("I ___ not hungry.", "fill", [], "am", "Use 'am' with I."),
    ],
    "Present simple": [
        ("He ___ football on Sundays.", "mcq", ["play", "plays", "playing", "is play"], "plays", "Add -s for he / she / it."),
        ("She ___ like coffee.", "mcq", ["don't", "doesn't", "isn't", "not"], "doesn't", "Use 'doesn't' + base verb with she."),
        ("___ you live near here?", "mcq", ["Do", "Does", "Are", "Is"], "Do", "Use 'Do' with you."),
        ("My sister ___ (work) in a bank.", "fill", [], "works", "Add -s for she."),
    ],
    "There is / There are": [
        ("There ___ a park near my house.", "mcq", ["is", "are", "be", "have"], "is", "'A park' is singular."),
        ("There ___ three chairs in the room.", "mcq", ["are", "is", "am", "has"], "are", "'Three chairs' is plural."),
        ("___ there a bank near here?", "mcq", ["Is", "Are", "Do", "Does"], "Is", "'A bank' is singular."),
        ("There ___ no milk in the fridge.", "fill", [], "is", "'Milk' is uncountable, so use 'is'."),
    ],
    "Articles (a, an, the)": [
        ("I bought ___ new phone.", "mcq", ["a", "an", "the", "some"], "a", "'New' starts with a consonant sound."),
        ("She has ___ umbrella.", "mcq", ["an", "a", "the", "two"], "an", "'Umbrella' starts with a vowel sound."),
        ("Please close ___ door.", "mcq", ["the", "a", "an", "some"], "the", "We mean a specific door."),
        ("My brother is ___ honest man.", "fill", [], "an", "'Honest' starts with a vowel sound (the h is silent)."),
    ],
    "Past simple": [
        ("Yesterday I ___ to the market.", "mcq", ["went", "go", "gone", "goes"], "went", "'Go' is irregular: went."),
        ("She ___ not call me last night.", "mcq", ["did", "do", "does", "was"], "did", "Use 'did not' + base verb."),
        ("___ you see the film last week?", "mcq", ["Did", "Do", "Were", "Have"], "Did", "Questions use 'Did' + base verb."),
        ("We ___ (watch) TV last night.", "fill", [], "watched", "Regular verbs add -ed."),
    ],
    "Comparatives and superlatives": [
        ("This bag is ___ than that one.", "mcq", ["cheaper", "cheapest", "more cheap", "most cheap"], "cheaper", "Short adjective + -er + than."),
        ("She is the ___ student in the class.", "mcq", ["smartest", "smarter", "more smart", "most smartest"], "smartest", "Superlative: the + -est."),
        ("This book is ___ interesting than the film.", "mcq", ["more", "most", "much", "many"], "more", "Long adjectives use 'more'."),
        ("Today is ___ (hot) than yesterday.", "fill", [], "hotter", "Double the final consonant: hot -> hotter."),
    ],
    "Prepositions of time and place": [
        ("The lesson starts ___ 9 o'clock.", "mcq", ["at", "in", "on", "by"], "at", "Use 'at' with clock times."),
        ("My birthday is ___ June.", "mcq", ["in", "on", "at", "to"], "in", "Use 'in' with months."),
        ("We have a meeting ___ Monday.", "mcq", ["on", "in", "at", "of"], "on", "Use 'on' with days."),
        ("The cat is sleeping ___ the sofa.", "fill", [], "on", "Use 'on' for a surface."),
    ],
    "Countable and uncountable nouns": [
        ("How ___ water do you drink?", "mcq", ["much", "many", "few", "a few"], "much", "'Water' is uncountable."),
        ("There aren't ___ apples left.", "mcq", ["any", "some", "much", "a"], "any", "Use 'any' in negatives."),
        ("I need some ___.", "mcq", ["advice", "advices", "a advice", "many advice"], "advice", "'Advice' is uncountable."),
        ("How ___ students are in your class?", "fill", [], "many", "'Students' is countable."),
    ],
    "Present perfect": [
        ("I ___ never been to Japan.", "mcq", ["have", "has", "am", "did"], "have", "I + have + past participle."),
        ("She has ___ in this city since 2020.", "mcq", ["lived", "live", "living", "lives"], "lived", "has + past participle."),
        ("We ___ just finished lunch.", "mcq", ["have", "has", "are", "did"], "have", "We + have + past participle."),
        ("He has lived here ___ five years.", "mcq", ["for", "since", "from", "during"], "for", "Use 'for' with a period of time."),
    ],
    "Modal verbs (must, should, have to)": [
        ("You ___ wear a seatbelt in a car. It is the law.", "mcq", ["must", "might", "could", "would"], "must", "Obligation: must."),
        ("You look tired. You ___ go to bed early.", "mcq", ["should", "can't", "mustn't", "won't"], "should", "Advice: should."),
        ("You ___ to pay. The museum is free.", "mcq", ["don't have", "mustn't", "shouldn't", "can't"], "don't have", "Not necessary: don't have to."),
        ("Students ___ use phones in the exam. It is not allowed.", "fill", [], "mustn't|must not", "Forbidden: mustn't."),
    ],
    "First conditional": [
        ("If it rains, we ___ at home.", "mcq", ["will stay", "stay", "would stay", "stayed"], "will stay", "if + present, will + base verb."),
        ("If you ___ hard, you will pass the exam.", "mcq", ["study", "will study", "studied", "would study"], "study", "Use present simple after if."),
        ("She will call you if she ___ time.", "mcq", ["has", "will have", "had", "would have"], "has", "Use present simple after if."),
        ("If he ___ (not/hurry), he will miss the bus.", "fill", [], "doesn't hurry|does not hurry", "Negative present simple."),
    ],
}

# Diagnostic: (skill, topic, level, question, type, options, answer, explanation) -- topics match activities
DIAGNOSTIC = [
    ("vocabulary", "Everyday objects", "A1", "I put my books in my ___.", "mcq", ["backpack", "window", "bus", "water"], "backpack", "A backpack is a bag you carry on your back."),
    ("vocabulary", "Home and town", "A1", "We eat dinner at the ___.", "mcq", ["table", "clock", "ticket", "laptop"], "table", "We eat at a table."),
    ("vocabulary", "Everyday objects", "A1", "Look at the ___. It is time to go.", "mcq", ["clock", "bottle", "cup", "chair"], "clock", "A clock shows the time."),
    ("vocabulary", "Travel", "A2", "Show your ___ at the gate before you board the train.", "mcq", ["ticket", "headache", "breakfast", "neighbour"], "ticket", "You need a ticket to travel."),
    ("vocabulary", "Daily life", "A2", "This sofa is very ___. I love sitting here.", "mcq", ["comfortable", "necessary", "available", "responsible"], "comfortable", "Comfortable describes a pleasant, restful feeling."),
    ("vocabulary", "Health and social", "A2", "I have a doctor's ___ at 3 p.m.", "mcq", ["appointment", "holiday", "kitchen", "suitcase"], "appointment", "An appointment is an arranged time to see someone."),
    ("vocabulary", "Work and study", "B1", "The ___ for this project is next Monday.", "mcq", ["deadline", "weather", "advantage", "environment"], "deadline", "A deadline is the latest time to finish something."),
    ("vocabulary", "Ideas and opinions", "B1", "I really ___ your help with my homework.", "mcq", ["appreciate", "compare", "apply", "borrow"], "appreciate", "Appreciate means to be thankful."),
    ("grammar", "To be (am, is, are)", "A1", "We ___ students.", "mcq", ["are", "is", "am", "be"], "are", "Use 'are' with we."),
    ("grammar", "Present simple", "A1", "She ___ to work by bus.", "mcq", ["goes", "go", "going", "is go"], "goes", "Add -es for she."),
    ("grammar", "Articles (a, an, the)", "A1", "I have ___ apple.", "mcq", ["an", "a", "the", "two"], "an", "'Apple' starts with a vowel sound."),
    ("grammar", "Past simple", "A2", "They ___ a film last night.", "mcq", ["watched", "watch", "watching", "watches"], "watched", "Finished action in the past."),
    ("grammar", "Comparatives and superlatives", "A2", "My house is ___ than yours.", "mcq", ["bigger", "biggest", "more big", "big"], "bigger", "Short adjective + -er + than."),
    ("grammar", "Prepositions of time and place", "A2", "I get up ___ 7 a.m.", "fill", [], "at", "Use 'at' with clock times."),
    ("grammar", "Present perfect", "B1", "I ___ lived here for ten years.", "mcq", ["have", "has", "did", "am"], "have", "I + have + past participle."),
    ("grammar", "First conditional", "B1", "If it ___ tomorrow, we will stay at home.", "mcq", ["rains", "will rain", "rained", "would rain"], "rains", "Present simple after if."),
]

# name, email, bio, experience, hourly rate, mode, status, [(skill, bands, description)]
TUTORS = [
    ("Maya Tan", "tutor@lingualearn.demo", "Friendly conversation coach who loves helping beginners speak with confidence.",
     "6 years teaching English to adults; CELTA certified.", 18, "Online", "approved",
     [("Conversation", "A1,A2,B1", "Relaxed speaking practice with everyday topics."), ("Vocabulary", "A1,A2", "Picture-based word learning.")]),
    ("Daniel Okafor", "tutor2@lingualearn.demo", "Grammar specialist who explains rules with clear examples and short drills.",
     "8 years in secondary schools and exam centres.", 22, "Online", "approved",
     [("Grammar", "A2,B1", "Tenses, conditionals and modals."), ("Exam preparation", "B1", "B1-level exam practice.")]),
    ("Priya Nair", "tutor3@lingualearn.demo", "Patient teacher for absolute beginners; step-by-step grammar foundations.",
     "4 years teaching A1-A2 learners.", 15, "Online", "approved",
     [("Grammar", "A1,A2", "Basic sentence patterns."), ("Vocabulary", "A1", "Core everyday words.")]),
    ("Lucas Meyer", "tutor4@lingualearn.demo", "Business English trainer: emails, meetings and interviews.",
     "10 years corporate training.", 28, "Online", "approved",
     [("Business English", "B1", "Workplace communication."), ("Conversation", "A2,B1", "Professional small talk.")]),
    ("Sofia Alvarez", "tutor5@lingualearn.demo", "Travel-focused lessons: airports, hotels, restaurants and directions.",
     "5 years; former tour guide.", 16, "Online or in person", "approved",
     [("Travel English", "A1,A2", "Survival English for trips."), ("Conversation", "A1,A2", "Role-play practice.")]),
    ("Hannah Lee", "tutor6@lingualearn.demo", "Vocabulary builder using topics, word families and spaced review.",
     "7 years; MA in Applied Linguistics.", 20, "Online", "approved",
     [("Vocabulary", "A2,B1", "Topic vocabulary and collocations."), ("Grammar", "B1", "Accuracy in writing.")]),
    ("Omar Haddad", "tutor7@lingualearn.demo", "Exam-focused tutor with practice tests and personalised feedback.",
     "9 years preparing students for English exams.", 24, "Online", "approved",
     [("Exam preparation", "A2,B1", "Test strategies."), ("Grammar", "A2,B1", "Accuracy drills.")]),
    ("Grace Lim", "tutor8@lingualearn.demo", "Encouraging tutor for conversation and everyday vocabulary at all three levels.",
     "3 years; volunteer English teacher.", 14, "Online", "approved",
     [("Conversation", "A1,A2", "Short daily speaking tasks."), ("Vocabulary", "A1,A2,B1", "Games and flashcards."), ("Travel English", "A1", "Basic travel phrases.")]),
    ("Ethan Brooks", "tutor9@lingualearn.demo", "Business communication coach (application pending review).",
     "5 years in HR and training.", 26, "Online", "pending",
     [("Business English", "B1", "Interviews and presentations.")]),
    ("Amira Yusuf", "tutor10@lingualearn.demo", "Grammar tutor for beginners (application pending review).",
     "2 years private tutoring.", 12, "Online", "pending",
     [("Grammar", "A1,A2", "Basics and practice.")]),
]
