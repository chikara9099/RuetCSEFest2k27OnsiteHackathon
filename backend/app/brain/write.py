"""Texts for callers and banks, from allowed facts only.

These fixed texts always work, also without AI. A caller's text can hold only what its parameters allow: there is no
way to pass a name, an account or a balance, so there is no way to leak one (CN-02).
"""

from app.brain.read import Language

_TEXTS: dict[str, tuple[str, str, str]] = {  # Bangla, Banglish, English
    "recovered": (
        "আপনার {lost} টাকার পুরোটাই আমরা আটকাতে পেরেছি। ফেরত পাওয়ার জন্য আপনার ব্যাংক যোগাযোগ করবে।",
        "Apnar {lost} takar purotai amra atkate perechi. Ferot pawar jonno apnar bank jogajog korbe.",
        "We stopped all of your {lost} Tk. Your bank will contact you about getting it back.",
    ),
    "partial": (
        "আপনার {lost} টাকার মধ্যে {held} টাকা আমরা আটকাতে পেরেছি। বাকি টাকা আমরা পৌঁছানোর আগেই চলে গেছে। আমরা দুঃখিত।",
        "Apnar {lost} takar moddhe {held} taka amra atkate perechi. Baki taka amra pouchanor agei chole geche. "
        "Amra dukkhito.",
        "We stopped {held} Tk of your {lost} Tk. The rest was gone before we could reach it. We are sorry.",
    ),
    "lost": (
        "আপনার {lost} টাকা আমরা আটকাতে পারিনি, আমরা দুঃখিত। থানায় জিডি করুন এবং কপিটি আপনার ব্যাংকে দিন।",
        "Apnar {lost} taka amra atkate parini, amra dukkhito. Thanay GD korun ar copy ta apnar bank e din.",
        "We could not stop your {lost} Tk, and we are sorry. Please file a police report and give your bank a copy.",
    ),
    "quarrel": (
        "এটি পণ্য বা লেনদেন নিয়ে বিরোধ, চুরি নয়। তাই আমরা টাকা আটকাতে পারি না। বিক্রেতা বা আপনার ব্যাংকের সঙ্গে কথা বলুন।",
        "Eta ponno ba lenden niye birodh, churi na. Tai amra taka atkate pari na. Bikreta ba apnar bank er shathe "
        "kotha bolun.",
        "This is a disagreement about goods or a deal, not theft, so we can't hold the money. "
        "Please talk to the seller or your bank.",
    ),
    "no_sign_of_theft": (
        "আমরা লেনদেনটি দেখেছি, কিন্তু রেকর্ডে চুরির প্রমাণ পাইনি, তাই টাকা আটকাইনি। নতুন তথ্য থাকলে আবার লিখুন।",
        "Amra lenden ta dekhechi, kintu record e churir proman paini, tai taka atkaini. "
        "Notun tothyo thakle abar likhun.",
        "We checked the payment, but the records show no sign of theft, so we did not hold the money. "
        "Please write again if you have new information.",
    ),
    "not_found": (
        "আপনার বলা লেনদেনটি আমরা রেকর্ডে খুঁজে পাইনি। লেনদেন নম্বর পেলে আবার লিখুন।",
        "Apnar bola lenden ta amra record e khuje paini. Transaction ID pele abar likhun.",
        "We could not find the payment you describe. Please write again when you have the transaction id.",
    ),
    "relative": (
        "আপনার রিপোর্ট আমরা পেয়েছি। অ্যাকাউন্টের মালিককে নিজে তার ব্যাংকে যোগাযোগ করতে বলুন। গোপনীয়তার কারণে আমরা আর কিছু জানাতে পারি না।",
        "Apnar report amra peyechi. Account er malik ke nije tar bank e jogajog korte bolun. "
        "Goponiyotar karone amra ar kichu janate pari na.",
        "We received your report. Please ask the account owner to contact their bank. "
        "For privacy reasons we can't tell you more.",
    ),
    "shared": (  # the owner and a relative both wrote, and both get this text
        "রিপোর্টটির কাজ আমরা শেষ করেছি। ফলাফল জানতে অ্যাকাউন্টের মালিক নিজে তার ব্যাংকে যোগাযোগ করুন।",
        "Report tar kaj amra shesh korechi. Folafol jante account er malik nije tar bank e jogajog korun.",
        "We have finished our work on this report. The account owner can ask their bank about the result.",
    ),
    "duplicate": (
        "এই বিষয়ে আমরা আগেই একটি রিপোর্ট পেয়েছি এবং সেটি নিয়ে কাজ করছি।",
        "Ei bishoye amra agei ekta report peyechi ar sheta niye kaj korchi.",
        "We already have a report about this and are working on it.",
    ),
    "released": (
        "আপনার টাকা আটকানো ভুল ছিল। আমরা তা ছেড়ে দিয়েছি এবং অসুবিধার জন্য দুঃখিত।",
        "Apnar taka atkano bhul chilo. Amra ta chere diyechi, oshubidhar jonno dukkhito.",
        "Your money should not have been frozen. We have released it, and we are sorry for the trouble.",
    ),
    "release_refused": (
        "আমরা আপনার অনুরোধ দেখেছি। এই টাকার উৎস রেকর্ডের সঙ্গে মেলে না, তাই এখন ছাড়া যাচ্ছে না। প্রমাণ থাকলে আপনার ব্যাংকে জমা দিন।",
        "Amra apnar onurodh dekhechi. Ei takar utsho record er shathe mele na, tai ekhon chara jacche na. "
        "Proman thakle apnar bank e joma din.",
        "We checked your request. The records do not support where this money came from, so the freeze stays for now. "
        "If you have proof, please give it to your bank.",
    ),
    "no_freeze": (
        "আমরা আপনার অ্যাকাউন্টে কোনো আটকানো টাকা পাইনি। সমস্যা থাকলে আপনার ব্যাংকে যোগাযোগ করুন।",
        "Amra apnar account e kono atkano taka paini. Shomossha thakle apnar bank e jogajog korun.",
        "We found no frozen money in your account. If the problem continues, please contact your bank.",
    ),
    "thanks": (
        "আপনার বার্তার জন্য ধন্যবাদ। ভালো থাকুন!",
        "Apnar message er jonno dhonnobad. Bhalo thakun!",
        "Thank you for your message. Take care!",
    ),
    "question": (
        "আমরা এর উত্তর নিশ্চিতভাবে জানি না। অনুগ্রহ করে আপনার ব্যাংকে যোগাযোগ করুন। কাউকে পিন বা কোড দেবেন না।",
        "Amra er uttor nishchit bhabe jani na. Doya kore apnar bank e jogajog korun. Kauke PIN ba code diben na.",
        "We are not sure of the answer. Please contact your bank. Never share your PIN or a code with anyone.",
    ),
    "spam": (
        "আমরা আপনার বার্তা পেয়েছি। এতে আমাদের করার কিছু নেই।",
        "Amra apnar message peyechi. Ete amader korar kichu nei.",
        "We received your message. There is nothing for us to do about it.",
    ),
}
_COLUMN = {Language.BANGLA: 0, Language.BANGLISH: 1, Language.ENGLISH: 2}


def caller_text(name: str, language: Language, *, lost: int = 0, held: int = 0) -> str:
    return _TEXTS[name][_COLUMN[language]].format(lost=f"{lost:,}", held=f"{held:,}")
