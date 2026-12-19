"""
vocabulary.py
Centralized domain vocabularies, brand registries, head nouns, and categorization keywords
for the circular and product normalizer subsystems.
"""

TOM_THUMB_STORE_BRANDS = [
    "Signature SELECT", "Signature Farms", "Lucerne", "O Organics", "Open Nature",
    "Waterfront BISTRO", "Primo Taglio", "Value Corner", "Soleil", "ReadyMeals",
    "Signature Care", "Signature Cafe", "Debi Lilly Design",
]

GIANT_STORE_BRANDS = [
    "Our Brand", "Giant", "Martin's", "Nature's Promise", "Taste of Inspirations",
    "Guiding Stars", "CareOne", "Smart Way", "Companion", "Guaranteed Value",
]

STORE_BRANDS = TOM_THUMB_STORE_BRANDS + GIANT_STORE_BRANDS

NATIONAL_BRANDS = [
    "McCormick", "Kraft", "Pillsbury", "Ro-Tel", "Libby's", "Bush's", "Mission",
    "Fage", "Horizon", "Daisy", "Philadelphia", "Lay's", "Cheetos", "Ruffles",
    "Doritos", "Tostitos", "Smartfood", "Frito Lay", "Utz", "Planters",
    "Cheez-It", "Goldfish", "Pringles", "Ritz", "Triscuit", "Wheat Thins", "Club", "Town House",
    "Coca-Cola", "Pepsi", "Gatorade", "Propel", "Budweiser", "Bud",
    "Canada Dry", "Schweppes", "Polar",
    "Shiner", "Corona", "Modelo", "Dos Equis", "Decoy", "Conundrum",
    "Kendall-Jackson", "Josh Cellars", "La Crema", "Meiomi", "Kim Crawford",
    "Chateau Ste. Michelle", "Bogle", "Robert Mondavi", "Barefoot", "Woodbridge",
    "Sutter Home", "Yellow Tail", "Cupcake", "Stella Rosa", "14 Hands", "Headsnapper",
    "Andre", "Firefly Ridge", "Ménage à Trois", "Chloe", "Nobilo", "Rold Gold",
    "Miss Vickie's", "Snapple", "Poppi", "Ozarka", "Sunny Delight",
    "Sparkling Ice", "Body Armor", "Dr. Pepper", "Powerade", "Vitamin Water", "Dasani", "Snuggle", "Purex",
    "Premier Protein",
    "Tina's", "Yoplait", "Chobani", "Dannon", "Oikos", "Two Good", "Tillamook", "Turkey Hill",
    "Silk", "International Delight", "Starbucks", "Gold Peak", "Simply",
    "Challenge", "Land O' Lakes",
    "Banquet", "BelGioioso", "Aleia's", "Sparkle", "Artesano",
    "Quaker", "Cap'n Crunch", "Life", "Campbell's", "Chef Boyardee", "Barilla",
    "Swanson", "College Inn", "Progresso", "Pacific Foods", "Knorr", "Kitchen Basics", "Imagine", "Lipton",
    "Dole", "Bolthouse Farms", "NatureSweet", "Fresh Express", "Taylor Farms",
    "Earthbound Farm", "Organic Girl", "Green Giant", "Birds Eye",
    "Driscoll's", "Sunkist", "Halo", "Cuties", "Chiquita", "Del Monte",
    "Stouffer's", "Lean Cuisine", "Perdue", "Tyson", "Oscar Mayer", "Marie Callender's",
    "Hormel", "Eckrich", "Johnsonville", "Smithfield", "Farmland", "Aidells", "Hatfield", "Butterball", "Jennie-O",
    "Sugardale", "Jimmy Dean", "Hillshire Farm", "Applegate", "Hebrew National", "Ball Park", "Nathan's",
    "General Mills", "Kellogg's", "Eggo", "Post", "Sargento", "Cabot", "Hidden Valley", "Ken's",
    "Ken's Steak House", "Marzetti", "Newman's Own", "Wish-Bone", "Heinz", "French's",
    "Hellmann's", "Best Foods", "Ocean Spray", "Las Palmas", "Mahatma",
    "Red Baron", "Ore-Ida", "Tide", "Downy",
    "Duncan Hines", "Betty Crocker", "Ghirardelli", "Nestlé Toll House", "Toll House",
    "Carnation", "Baker's", "Hershey's", "Domino", "C&H", "Crisco", "Gold Medal", "King Arthur",
    "Jell-O", "PAM", "Fleischmann's", "Arm & Hammer", "Morton", "Smucker's", "Jif", "Skippy",
    "Peter Pan", "Nutella", "Log Cabin", "Mrs. Butterworth's", "Pearl Milling Company",
    "Cape Cod", "Snyder's of Hanover", "Late July",
    "CLIF", "Clif Bar", "LUNA", "KIND", "Larabar", "Nature Valley", "RXBAR", "Think!", "Quest",
]

DEPARTMENT_BANNERS = {
    "meat", "meat & seafood", "produce", "deli", "bakery", "dairy",
    "frozen", "grocery", "groceries", "floral", "general merchandise", "beer & wine", "beer", "wine",
    "fresh produce", "fresh meat & seafood", "deli & bakery", "pharmacy", "freshpass",
    "personal care & health", "pet care", "household essentials",
    "unlimited same-day delivery", "same-day delivery", "pick up or delivery", "delivery", "pick up",
    "from your full service butcher block",
    "full service butcher block",
    "butcher block",
    "service butcher block",
    "from our service butcher block",
    "from your butcher block",
    "from our butcher block",
    "full service meat counter",
    "service seafood counter",
    "from our bakery",
    "from our deli",
}

HEAD_NOUN_PATTERNS = [
    r"Greenhouse\s+Grown\s+(?:Salad\s+(?:Blends?|Kits?|Bowls?))",
    r"Salad\s+(?:Blends?|Kits?|Bowls?)(?:\s+or\s+(?:Salad\s+)?(?:Blends?|Kits?|Bowls?))?",
    r"(?:Baby\s+Bella\s+|White\s+|Portabella\s+|Button\s+)?Mushrooms?",
    r"(?:Chicken\s+)?Breasts?",
    r"Whole\s+Chickens?",
    r"(?:Chicken\s+)?(?:Thighs|Drumsticks|Wings|Tenders|Cutlets)",
    r"Pork\s+Loin\s+Chops?|Pork\s+Loin|Pork\s+Chops?|Pork\s+(?:Butt|Shoulder)(?:\s+Roasts?)?|Pork\s+Tenderloins?|Pork\s+(?:Spare\s*)?Ribs?|Baby\s+Back\s+Ribs?|Catfish(?:\s+Nuggets?|\s+Fillets?)?|Shrimp|Salmon|Tilapia|Cod",
    r"Ham(?:\s+Steaks?)?",
    r"Cheese|Cheddar|Mozzarella|Swiss|Provolone|Parmesan\s+Cheese",
    r"Squash|Pumpkin(?:s)?|Potato(?:es)?|Apple(?:s)?|Grape(?:s)?|Pear(?:s)?|Melon(?:s)?|Cucumbers?",
    r"Pepper(?:s)?|Onion(?:s)?|Tomato(?:es)?|Orange(?:s)?|Citrus|Peach(?:es)?|Plum(?:s)?",
    r"(?:Straw|Blue|Rasp|Black)?berr(?:ies|y)|Parfaits?|Tortillas?|Pizza\s+Crusts?|Crusts?",
    r"Bread|Buns|Rolls|Butter|Yogurt|Milk|Eggs",
    r"Sugar|Flour|Frosting|Cakes?|Brownies?|Muffins?|Cookies?|Pies?",
    r"Sausage\s+(?:Links|Patties|Rolls)|Sausage|Bacon",
    r"Dressing",
    r"(?:Potato\s+|Tortilla\s+)?Chips?",
    r"Pretzels?",
    r"Crackers?",
    r"Trays?|Platters?",
    r"Bars?",
    r"Beer",
    r"Soups?",
    r"Pastas?",
    r"Cereals?",
]

COMMON_HEAD_NOUNS_PATTERN = "|".join(HEAD_NOUN_PATTERNS)

KNOWN_HEAD_NOUN_WORDS = set(
    "pumpkins pumpkin squash potatoes potato apples apple grapes grape pears pear melons melon peppers pepper onions onion tomatoes tomato oranges orange citrus peaches peach plums plum cucumbers cucumber berries berry strawberries strawberry blueberries blueberry raspberries raspberry blackberries blackberry cheese mushrooms parfait parfaits tortillas crust crusts bread buns rolls butter yogurt milk eggs bacon ham chicken breasts thighs drumsticks tenders cutlets wings chops roast roasts pork loin butt shoulder tenderloin catfish nuggets ribs shrimp salmon tilapia cod pies pie sugar flour frosting cake cakes brownie brownies muffins muffin cookies cookie chips chip pretzels pretzel crackers cracker tray trays platter platters bars bar beer soda cereal soup pasta beans sauce broth dip salsa hummus pizza water tea coffee juice".split()
)

MEAT_KEYWORDS = (
    "chicken", "beef", "pork", "turkey", "roast", "steak", "steaks",
    "chop", "chops", "rib", "ribs", "thigh", "thighs", "breast", "breasts",
    "drumstick", "drumsticks", "wing", "wings", "tenderloin", "brisket",
    "sausage", "bacon", "loin",
)

FOOD_KEYWORDS = {
    "bacon", "lunchmeat", "sausage", "chicken", "beef", "pork", "steak",
    "roast", "fillet", "fillets", "shrimp", "salmon", "cheese", "eggs",
    "milk", "butter", "bread",
}

SEASONING_KEYWORDS = (
    "taco seasoning", "seasoning mix", "gravy mix", "fajita seasoning",
    "chili seasoning", "sloppy joe seasoning",
)

DELI_BRANDS = (
    "Primo Taglio", "Dietz & Watson", "Boar's Head",
)

# Canonical brand alias mapping for truncated or alternate circular spellings.
# Prefer adding spelling variants here instead of creating one-off rules in rules.py.
BRAND_ALIASES = {
    "Lays": "Lay's",
    "Cheez It": "Cheez-It",
    "Josh": "Josh Cellars",
    "Menage A Trois": "Ménage à Trois",
    "BodyArmor": "Body Armor",
    "Dr Pepper": "Dr. Pepper",
    "Land O Lakes": "Land O' Lakes",
    "Bolthouse": "Bolthouse Farms",
    "Marie Callenders": "Marie Callender's",
    "Hillshire Farms": "Hillshire Farm",
    "Ore Ida": "Ore-Ida",
    "Nestle Toll House": "Nestlé Toll House",
    "Hershey": "Hershey's",
    "Jello": "Jell-O",
    "Dietz Watson": "Dietz & Watson",
}

# Category head-noun completion when a circular prints only a bare brand name
# (e.g., "Josh Cellars" -> "Josh Cellars Wine").
BARE_BRAND_HEAD_NOUNS = {
    "Josh Cellars": "Wine",
}

# Leading modifier adjectives that inherit the immediately preceding chunk's brand
# when a multi-item circular tile drops the repeated brand prefix
# (e.g., "Lay's, 4.75-6 oz., Baked 6.25-7.62 oz." -> "Lay's Baked 6.25-7.62 oz").
BRAND_CONTINUATION_MODIFIERS = (
    "baked", "kettle", "wavy", "poppables", "stax",
    "sugar free", "zero sugar", "reduced fat", "diet", "mini", "minis",
)
