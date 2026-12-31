"""Local defaults for familiar software and sites. Overrides win for exact names."""

CATEGORIES = ("Productivity", "Social", "Gaming", "Entertainment", "Education", "AI", "Other")

APP_GROUPS = {
    "Productivity": ("visual studio code", "vs code", "microsoft excel", "excel", "microsoft word", "word",
                     "microsoft powerpoint", "powerpoint", "microsoft teams", "outlook", "onenote", "notion", "slack", "figma"),
    "Social": ("discord", "whatsapp", "whatsapp.root", "whatsapp desktop", "telegram", "signal"),
    "Gaming": ("steam", "epic games launcher", "valorant", "minecraft", "minecraft launcher", "roblox", "roblox game client", "riot client"),
    "Entertainment": ("spotify", "netflix", "vlc media player"),
    "AI": ("chatgpt", "claude", "google gemini"),
}
SITE_GROUPS = {
    "Productivity": ("docs.google.com", "drive.google.com", "gmail.com", "mail.google.com", "github.com", "notion.so", "figma.com", "slack.com"),
    "Social": ("instagram.com", "discord.com", "whatsapp.com", "reddit.com", "x.com", "facebook.com", "linkedin.com"),
    "Gaming": ("steampowered.com", "epicgames.com", "roblox.com", "minecraft.net", "chess.com"),
    "Entertainment": ("youtube.com", "netflix.com", "spotify.com", "twitch.tv"),
    "Education": ("coursera.org", "leetcode.com", "classroom.google.com", "khanacademy.org"),
    "AI": ("chatgpt.com", "openai.com", "claude.ai", "gemini.google.com"),
}


def default_category(kind, name):
    name = name.casefold()
    groups = APP_GROUPS if kind == "app" else SITE_GROUPS
    for category, names in groups.items():
        if name in names or (kind == "site" and any(name.endswith("." + host) for host in names)):
            return category
    return None


def category_for(kind, name, overrides):
    stored = overrides.get((kind, name))
    return stored if stored is not None else default_category(kind, name)


def session_category(app, site, estimated, overrides):
    # Only confirmed site reports can override the foreground application's category.
    if site and not estimated:
        category = category_for("site", site, overrides)
        if category is not None:
            return category
    return category_for("app", app, overrides) or "Other"
