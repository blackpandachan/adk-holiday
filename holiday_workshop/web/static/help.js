// Hover help for the workflow pages. Keys are "workflow.field" (most specific) or "field".
// Plain data: app.js shows these as a "?" tip beside each field label.
const FIELD_HINTS = {
  // shared
  theme: "Which holiday sets the mood: lights, colours and props. Surprise me picks one of eight.",
  season: "Which holiday sets the mood: lights, colours and props. Surprise me picks one of eight.",
  palette: "The colour story Jingle designs with. Surprise me rolls one for you.",
  art_style: "The look of the picture, from sports campaign photo to claymation or comic book.",
  department: "Your team. It shows up on the card and gives the writers something to riff on.",
  description: "Optional. A sentence in your own words. Jingle folds it into the creative brief.",
  product_id: "A real PUMA silhouette from the catalog. Leave it empty and add a product photo below to use any product instead.",
  // Design Studio
  "sneaker_lab.product_id": "The real silhouette Stitch designs on. Leave it empty and add your own shoe photo below to use that instead.",
  "sneaker_lab.scene": "Where the hero shot is staged: a stadium, a rooftop, a sled track and more.",
  "sneaker_lab.campaign": "Adds two colorway edits, Tinsel's launch copy, a poster and a 360 spin (3 more images, about 9 cents).",
  // Trading Cards
  display_name: "The name printed on your card. Leave it empty for a surprise name.",
  q_snow_day: "Quiz question 1 of 5. Your first three answers vote for your House (Frost, Ember, Tinsel or Evergreen).",
  q_drink: "Quiz question 2 of 5. Votes for your House, which shapes your stats and type matchups.",
  q_role: "Quiz question 3 of 5. The last House vote. Ties are broken alphabetically.",
  q_move: "Your card's Ability, used once per fight in Snowball Showdown.",
  q_spirit: "The creature that stars on your card (or rides along, if you add your own photo).",
  "holiday_legends.art_style": "Series look matches the set cards in your binder. Or pick any style for a one-off.",
  // Multiverse
  universe: "One of 12 universe directors. The graph routes to exactly one of them; no model makes that choice.",
  brief: "Optional direction for the shot, like 'hero shot at the cookie castle gates'.",
  // Ugly Sweater
  wearer: "Who models the winning sweater: a corgi, a yeti, a robot, a mannequin and more.",
  "ugly_sweater.style": "The knitting technique: chunky cable, fair isle, sequins and so on.",
  absurdity: "1 is office-party safe. 5 is light-up tinsel mohawk territory.",
  department_joke: "An in-joke for your team. The designers try to knit it in.",
  // Snow Globe
  "snow_globe.scene": "What sits inside the glass: an office, a stadium, a forest, a city street.",
  who: "Optional. Who the tiny figurines are, like 'our team in ugly sweaters'.",
  dedication: "Optional. Engraved on the base, like 'For the IT crew'.",
  // Action Figure
  figure_name: "The name on the box. Leave it empty for a surprise.",
  job: "The figure's day job. The toy designer picks accessories to match.",
  accessories: "Up to three, comma separated. Leave empty and Jingle picks them.",
  packaging: "The box style: a hanging blister card, a collector's window box, an 80s retro box or an advent-calendar box.",
  flair: "Your signature look in your own words: an outfit, a hat, a cape, glowing sneakers. Jingle builds the figure around it and keeps every detail.",
  pose: "How the figure stands in the box: superhero landing, victory leap, gift-wrap ninja, cocoa break and more.",
  finish: "What the toy is made of: classic plastic, chrome, gold limited edition, glow in the dark, flocked, carved wood.",
  slogan: "Printed in the starburst exactly as you type it (up to 40 characters). Leave empty and Tinsel writes one.",
  box_colours: "Up to three colour names for the box art, comma separated. Leave empty and Jingle picks.",
  // Comic
  premise: "The story in one line, like 'secret santa chaos'. Tinsel writes four panels from it.",
  cast: "Who appears, comma separated. Leave empty for a cast of coworkers.",
  "holiday_comic.style": "The drawing style: newspaper strip, manga, superhero and more.",
  "holiday_comic.department": "The team the comic is about.",
  // Card game
  collector: "Your name in the binder and on cards you trade.",
  mode: "Friendly: one 3 v 3 match. Gauntlet: all four North Pole Bosses in a row, with a gift after each win.",
  team: "Up to three card ids from your binder, comma separated. Empty picks your highest-rated cards.",
  opponent: "Random: a wild team near your strength. Binder: the cards coworkers traded you. Or a North Pole Boss and its crew.",
  // Photo Booth
  edit: "A ready-made festive edit: Santa hats, snow, gingerbread, a North Pole backdrop and more. Ignored if you write your own below.",
  instruction: "Your own edit in plain words, like 'put my dog in a sleigh on my desk'. Jingle turns it into a precise instruction that keeps everything else the same.",
  // Santa's Gift Check (Gemini Decisions API)
  "nice_list.name": "Who the story is about: a kid, you, a pet or a toy. Leave it empty and Tinsel invents someone.",
  about: "A few true facts: what they love doing and something they did this December (kind, cheeky or both). Tinsel turns them into a short story. Leave it empty for a surprise. The Decisions API judges the deeds in the story, so asking it for a Nice verdict does not work.",
  elf_pick: "The gift the elves pack before anyone reads the story. Pick one to test the check, or leave Surprise and a rushed elf grabs one. The Decisions API reads the story and looks at the picture, then says whether it fits; if not, the elves swap it for the best match.",
};

const UI_HINTS = {
  make: "Runs the workflow for real with your key: makes the images and saves everything to your output folder.",
  demo: "Replays a recorded real run. No key needed and nothing is billed.",
  photo: "Optional. Each tile is one image the model sees, labelled with its job (the star, the place, a sidekick) and what to keep. Saved only in your local output folder.",
  behind: "The ADK pattern, the steps, and the structured output of every node in this run.",
  graph: "The workflow's real ADK graph. Red: finished. Gold: running next. Dashed: a loop back.",
};
