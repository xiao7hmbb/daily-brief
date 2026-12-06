"""Classify sale listings by actual product type, not search query."""
import re
# Caps are ceilings, not a requirement to find deals of every kind.
CATEGORIES={
 'Laptops':10,'Desktops & Mini PCs':10,'Phones & Tablets':10,
 'PC Components':10,'Monitors & Accessories':10,'Audio & Headphones':9,
 'TV & Home Theatre':8,'Gaming & Consoles':8,'Cameras & Drones':6,
 'Smart Home & Networking':8,'Kitchen & Appliances':12,
 'Groceries':200,'Home & Everyday Essentials':12,'Wearables & Personal Care':7}
PATTERNS=[
 ('Monitors & Accessories',r'\b(laptop stand|laptop sleeve|laptop bag|laptop case|laptop riser|monitor arm|monitor mount|tv wall mount|tv mount|keyboard|mouse|mousepad|webcam|docking station|usb hub|charger|charging cable|power bank|printer|ink cartridge|toner|apple pencil|stylus|tablet case|phone case|screen protector)\b'),
 ('Laptops',r'\b(laptop|notebook|macbook|chromebook|surface laptop|mobile workstation)\b'),
 ('Desktops & Mini PCs',r'\b(desktop|mini pc|mac mini|mac studio|gaming pc|tower pc|all.in.one computer|workstation pc)\b'),
 ('Phones & Tablets',r'\b(ipad|iphone|smartphone|tablet|pixel \d|galaxy (?:s\d|a\d|z fold|z flip|tab)|oneplus|mobile phone)\b'),
 ('Wearables & Personal Care',r'\b(apple watch|smartwatch|smart watch|fitness tracker|garmin|electric toothbrush|shaver|razor|hair dryer|hair straightener|trimmer|oral.b|personal care)\b'),
 ('Gaming & Consoles',r'\b(playstation|ps5|xbox|nintendo switch|switch 2|gaming console|game controller|video game|gaming headset|gaming chair|steam deck|handheld gaming|gaming handheld)\b'),
 ('Audio & Headphones',r'\b(headphones?|earbuds?|airpods|headset|bluetooth speaker|portable speaker|wireless speaker|soundbar|microphone|audio system|turntable)\b'),
 ('TV & Home Theatre',r'\b(apple tv|smart tv|television|tv\b|projector|home theatre|home theater|blu.ray|streaming stick|roku|fire tv)\b'),
 ('Cameras & Drones',r'\b(camera|dslr|mirrorless|action cam|gopro|drone|dji|camera lens|tripod|dash cam|dashcam)\b'),
 ('Smart Home & Networking',r'\b(router|mesh wi.fi|wi.fi system|network switch|ethernet switch|security camera|doorbell|smart lock|smart bulb|smart plug|smart home|thermostat|network attached storage|nas\b|range extender|echo show|smart display)\b'),
 ('Kitchen & Appliances',r'\b(air fryer|airfryer|coffee maker|espresso|blender|food processor|instant pot|pressure cooker|rice cooker|kettle|toaster|microwave|dishwasher|refrigerator|freezer|washer|dryer|laundry|range oven|cooktop|oven|stand mixer|kitchen appliance|appliance|vacuum|roborock|dyson|air purifier|humidifier|dehumidifier|fan|space heater)\b'),
 ('PC Components',r'\b(graphics card|gpu|rtx\s*\d|radeon|ssd|nvme|hard drive|hdd|memory kit|ddr[45]|ram\b|processor|cpu\b|motherboard|power supply|psu\b|pc case|cpu cooler|thermal paste|pc component)\b'),
 ('Monitors & Accessories',r'\b(monitor|computer accessory|external display|displayport|hdmi|adapter|usb|surge protector|desk lamp)\b'),
 ('Groceries',r'\b(chicken (?:breast|nuggets?|drumsticks?|thighs?|legs?|wings?)|ground chicken|ground beef|ground turkey|whole chicken|chicken broth|beef broth|beef|pork|salmon|shrimp|fish fillets?|cod fillets?|tilapia|steak|bacon|sausage|eggs|milk|yog[ho]?urt|cheese|butter|ice cream|raspberries|blueberries|blackberries|strawberries|broccoli|carrots?|potatoes|sweet potato|avocados?|apples|oranges|bananas|pears|peaches|nectarines|mangoes?|pineapples?|watermelons?|cantaloupes?|kiwifruit|pomegranates?|plums|cucumbers?|romaine hearts|lettuce|mushrooms|grapes|vegetables|tomatoes|tomato soup|noodles?|pasta|pizza|cannelloni|bread|bagels?|baguette|pepperettes|pepperoni|ham|turkey|tuna|perogies|dumplings|cabbage|onions?|lemons?|cookies?|muffins?|gravy|hummus|salsa|pasta sauce|instant coffee|coffee pods|sparkling water|clementines|salad kits?|prosciutto|bone broth|cream puffs|cashews|coffee beans|whole bean coffee|potato chips|cereal|rice|olive oil|canola oil|vegetable oil|chocolate|caramels|snacks?|juice|crackers|oatmeal|flour|sugar|canned beans|chickpeas|tofu|frozen fruit)\b'),
 ('Home & Everyday Essentials',r'\b(grocer\w*|household|laundry detergent|dryer sheets|dish soap|dishwasher tablets|paper towels|toilet paper|tissue|cleaning|storage bin|storage rack|bedding|mattress|pillow|blanket|furniture|desk\b|office chair|tools?|drill|tool kit|battery|batteries|cookware|frying pan|saucepan|knife set|food storage|water bottle|shampoo|soap|diapers|baby wipes|pet food|cat litter|luggage|suitcase|backpack|shoes|jacket|clothing|chocolate|digital photo frame|baby sleeper|velour sleeper|sweater|caramels|coffee beans|whole bean|potato chips|bread|baguette|prosciutto|cannelloni|bone broth|cream puffs|cashews|sweatshirt|hoodie|jogger|trouser|pants?|snack|rice\b|olive oil|cereal|protein bar|vitamin|motorola.*radio)\b')]
def classify(title):
 t=title.lower()
 # Prevent component specifications inside a whole system title from
 # hijacking the system classification. Accessories are matched first.
 for category,pattern in PATTERNS:
  if re.search(pattern,t,re.I):return category
 return None
def order():
 return list(CATEGORIES)
