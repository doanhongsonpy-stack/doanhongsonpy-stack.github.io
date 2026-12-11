(function () {
  "use strict";

  var TOXIN_DB = [
    { name: "Grapes & Raisins", category: "Food", dog: "EMERGENCY", cat: "TOXIC", note: "Can trigger acute, life-threatening kidney failure in dogs even in small amounts." },
    { name: "Xylitol (Birch Sugar)", category: "Sweetener", dog: "EMERGENCY", cat: "CAUTION", note: "Found in sugar-free gum, peanut butter, and baked goods; causes rapid hypoglycemia and liver failure in dogs." },
    { name: "True Lilies (Easter, Asiatic, Daylily)", category: "Plant", dog: "CAUTION", cat: "EMERGENCY", note: "Extreme danger to cats: even tiny specks of pollen or vase water can cause fatal kidney failure." },
    { name: "Dark & Baker's Chocolate", category: "Food", dog: "TOXIC", cat: "TOXIC", note: "Contains theobromine and caffeine; baking chocolate and cocoa powder carry the highest risk." },
    { name: "Onions, Garlic & Chives", category: "Food", dog: "TOXIC", cat: "TOXIC", note: "Damages red blood cells (hemolytic anemia) whether raw, cooked, or powdered in broths." },
    { name: "Macadamia Nuts", category: "Food", dog: "TOXIC", cat: "CAUTION", note: "Causes hind-leg weakness, tremors, and fever in dogs within 12 hours of ingestion." },
    { name: "Sago Palm", category: "Plant", dog: "EMERGENCY", cat: "EMERGENCY", note: "Every part—especially the seeds—contains cycasin, which can cause severe liver failure." },
    { name: "Cocoa Bean Mulch", category: "Yard", dog: "TOXIC", cat: "TOXIC", note: "Garden mulch made from cocoa shells attracts dogs with chocolate scent and contains theobromine." },
    { name: "Tea Tree Oil (Melaleuca)", category: "Cleaner / Oil", dog: "TOXIC", cat: "EMERGENCY", note: "Concentrated essential oil absorbs through skin and paws; cats lack liver enzymes to clear phenols." },
    { name: "Pine & Phenol Floor Cleaners", category: "Cleaner / Oil", dog: "CAUTION", cat: "EMERGENCY", note: "Avoid pine-oil and phenolic disinfectants on floors where cats walk and groom paws." },
    { name: "Ethylene Glycol Antifreeze", category: "Household", dog: "EMERGENCY", cat: "EMERGENCY", note: "Sweet-tasting driveway leaks; requires immediate emergency veterinary antidote within hours." },
    { name: "Ibuprofen / Naproxen / Acetaminophen", category: "Medication", dog: "EMERGENCY", cat: "EMERGENCY", note: "Human NSAIDs and pain relievers cause stomach ulcers, kidney injury, and severe red-cell damage in cats." },
    { name: "Pothos & Philodendron", category: "Plant", dog: "TOXIC", cat: "TOXIC", note: "Insoluble calcium oxalate crystals cause immediate mouth burning, drooling, and pawing." },
    { name: "Tulips & Daffodils (Bulbs)", category: "Plant", dog: "TOXIC", cat: "TOXIC", note: "Bulbs hold the highest toxin concentration; causes vomiting, drooling, and heart rhythm issues." },
    { name: "Alcohol & Raw Yeast Dough", category: "Food", dog: "EMERGENCY", cat: "EMERGENCY", note: "Unbaked bread dough expands in the stomach and ferments into ethanol." },
    { name: "Cooked Poultry & Rib Bones", category: "Food", dog: "TOXIC", cat: "TOXIC", note: "Cooked bones splinter easily and can puncture the esophagus, stomach, or intestines." },
    { name: "Avocado (Pit & Skin)", category: "Food", dog: "CAUTION", cat: "CAUTION", note: "Pit poses a serious choking/obstruction hazard; flesh in large amounts can cause GI upset." },
    { name: "Macaroni / Plain Boiled Chicken", category: "Food", dog: "SAFE", cat: "SAFE", note: "Safe unseasoned without butter, garlic, onion powder, or salt." },
    { name: "Plain Canned Pumpkin (100% Pure)", category: "Food", dog: "SAFE", cat: "SAFE", note: "Great fiber source—double-check the label to confirm no nutmeg, sugar, or xylitol." },
    { name: "Blueberries", category: "Food", dog: "SAFE", cat: "SAFE", note: "Antioxidant-rich low-calorie treat when washed and fed in moderation." },
    { name: "Carrots (Raw or Steamed)", category: "Food", dog: "SAFE", cat: "SAFE", note: "Crunchy, low-calorie snack; slice into bite-sized pieces for small dogs." },
    { name: "Cooked Plain Salmon", category: "Food", dog: "SAFE", cat: "SAFE", note: "Healthy omega-3 protein once fully cooked and completely deboned." },
    { name: "Spider Plant & Parlor Palm", category: "Plant", dog: "SAFE", cat: "SAFE", note: "ASPCA-listed non-toxic houseplants suitable for curious indoor cats and dogs." },
    { name: "Boston Fern & Calathea", category: "Plant", dog: "SAFE", cat: "SAFE", note: "Pet-safe leafy indoor plants that add greenery without oxalate irritation." },
    { name: "Lawn Fertilizer (Freshly Applied)", category: "Yard", dog: "CAUTION", cat: "CAUTION", note: "Keep pets off treated lawns until granules are watered in and grass is 100% dry (24–72 hrs)." },
    { name: "Chlorine Bleach (Diluted)", category: "Cleaner / Oil", dog: "CAUTION", cat: "CAUTION", note: "Keep pets out until rinsed thoroughly and dry; never mix bleach with vinegar or ammonia." },
    { name: "Sodium Chloride Ice Melt", category: "Yard", dog: "CAUTION", cat: "CAUTION", note: "Irritates paw pads and causes upset stomach if licked; wipe paws with lukewarm water after walks." },
    { name: "Corn on the Cob", category: "Food", dog: "EMERGENCY", cat: "CAUTION", note: "Corn kernels are digestible, but swallowed cob pieces frequently cause life-threatening intestinal blockages." },
    { name: "Peanut Butter (Xylitol-Free)", category: "Food", dog: "SAFE", cat: "CAUTION", note: "Safe enrichment treat for dogs ONLY after checking ingredients for xylitol/birch sugar." },
    { name: "Plain Watermelon (Seedless)", category: "Food", dog: "SAFE", cat: "SAFE", note: "Hydrating summer snack once rind and all seeds are removed." }
  ];

  var STATUS_META = {
    EMERGENCY: { cls: "status-emergency", label: "EMERGENCY VET NOW" },
    TOXIC: { cls: "status-toxic", label: "TOXIC — AVOID" },
    CAUTION: { cls: "status-caution", label: "USE CAUTION" },
    SAFE: { cls: "status-safe", label: "PET-SAFE" }
  };

  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function trackToolUse(toolName) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ event: "tool_interact", tool_name: toolName });
    if (typeof window.gtag === "function") {
      window.gtag("event", "tool_interact", { tool_name: toolName });
    }
  }

  function initToxinChecker() {
    var input = document.getElementById("toxin-search");
    var out = document.getElementById("toxin-results");
    var chips = document.querySelectorAll(".toxin-chip");
    if (!input || !out) return;

    function render(query) {
      var q = String(query || "").trim().toLowerCase();
      var matches = q
        ? TOXIN_DB.filter(function (row) {
            return (
              row.name.toLowerCase().indexOf(q) !== -1 ||
              row.category.toLowerCase().indexOf(q) !== -1 ||
              row.note.toLowerCase().indexOf(q) !== -1
            );
          })
        : TOXIN_DB.slice(0, 8);

      if (!matches.length) {
        out.innerHTML =
          '<p class="tool-empty">No exact match in quick list. If your pet ingested an unknown plant, cleaner, or medication, call <strong>ASPCA Animal Poison Control: (888) 426-4435</strong>.</p>';
        return;
      }

      out.innerHTML = matches
        .slice(0, 8)
        .map(function (row) {
          var dMeta = STATUS_META[row.dog] || STATUS_META.CAUTION;
          var cMeta = STATUS_META[row.cat] || STATUS_META.CAUTION;
          return (
            '<div class="toxin-card">' +
            '<div class="toxin-card-head">' +
            "<strong>" + escapeHtml(row.name) + "</strong>" +
            '<span class="toxin-cat">' + escapeHtml(row.category) + "</span>" +
            "</div>" +
            '<div class="toxin-badges">' +
            '<span class="status-pill ' + dMeta.cls + '">Dogs: ' + dMeta.label + "</span>" +
            '<span class="status-pill ' + cMeta.cls + '">Cats: ' + cMeta.label + "</span>" +
            "</div>" +
            '<p class="toxin-note">' + escapeHtml(row.note) + "</p>" +
            "</div>"
          );
        })
        .join("");
    }

    input.addEventListener("input", function () {
      render(input.value);
    });
    chips.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var val = btn.getAttribute("data-query") || "";
        input.value = val;
        render(val);
        trackToolUse("toxin_checker");
      });
    });
    render("");
  }

  function initAsphaltCalc() {
    var tempEl = document.getElementById("air-temp");
    var tempVal = document.getElementById("air-temp-val");
    var surfEl = document.getElementById("surface-type");
    var sunEl = document.getElementById("sun-level");
    var out = document.getElementById("asphalt-result");
    if (!tempEl || !surfEl || !sunEl || !out) return;

    function update() {
      var air = parseInt(tempEl.value, 10) || 85;
      if (tempVal) tempVal.textContent = air + "°F";
      var surf = surfEl.value;
      var sun = sunEl.value;

      var boost = 0;
      if (surf === "asphalt") boost = sun === "direct" ? 52 : sun === "partial" ? 30 : 8;
      else if (surf === "turf") boost = sun === "direct" ? 45 : sun === "partial" ? 26 : 6;
      else if (surf === "concrete") boost = sun === "direct" ? 28 : sun === "partial" ? 16 : 4;
      else boost = sun === "direct" ? 8 : 2;

      var surfTemp = air + boost;
      var verdict, cls, advice;
      if (surfTemp >= 135) {
        cls = "status-emergency";
        verdict = "DANGER — BLISTERS PAWS IN UNDER 60 SECONDS";
        advice = "Do NOT walk on this surface barefoot. Move walks to shaded grass or wait until dawn/dusk.";
      } else if (surfTemp >= 120) {
        cls = "status-toxic";
        verdict = "TOO HOT — HIGH BURN RISK";
        advice = "Fails the 7-second back-of-hand test. Use breathable mesh dog boots or stay on grass.";
      } else if (surfTemp >= 105) {
        cls = "status-caution";
        verdict = "WARM — TEST FOR 7 SECONDS FIRST";
        advice = "Press the back of your hand to the ground for 7 seconds before walking; carry water.";
      } else {
        cls = "status-safe";
        verdict = "SAFE PAW TEMPERATURE";
        advice = "Safe for normal dog walks; inspect paw pads afterward if walking on rough gravel.";
      }

      out.innerHTML =
        '<div class="calc-metric">Estimated Surface Temp: <strong>' + surfTemp + '°F</strong></div>' +
        '<span class="status-pill ' + cls + '">' + verdict + "</span>" +
        '<p class="toxin-note">' + advice + "</p>";
    }

    [tempEl, surfEl, sunEl].forEach(function (el) {
      el.addEventListener("input", function () {
        update();
        trackToolUse("asphalt_calculator");
      });
    });
    update();
  }

  function initHepaCalc() {
    var lenEl = document.getElementById("room-len");
    var widEl = document.getElementById("room-wid");
    var tierEl = document.getElementById("pet-shed-tier");
    var out = document.getElementById("hepa-result");
    if (!lenEl || !widEl || !tierEl || !out) return;

    function update() {
      var l = Math.max(4, parseFloat(lenEl.value) || 14);
      var w = Math.max(4, parseFloat(widEl.value) || 16);
      var sqft = Math.round(l * w);
      var factor = parseFloat(tierEl.value) || 0.75;
      var minCadr = Math.round(sqft * factor);
      var preWash = factor >= 0.85 ? "Every 7–10 days" : "Every 14 days";

      out.innerHTML =
        '<div class="calc-metric">Room Area: <strong>' + sqft + ' sq ft</strong> &rarr; Min Smoke/Dander CADR: <strong>' + minCadr + ' CFM</strong></div>' +
        '<p class="toxin-note">Look for a True HEPA H13 unit rated at least <strong>' + minCadr + ' CADR</strong> (4.8–5 air changes/hour) with an activated carbon pellet stage and ZERO ozone/ionizer. Vacuum the washable pre-filter <strong>' + preWash + '</strong>.</p>';
    }

    [lenEl, widEl, tierEl].forEach(function (el) {
      el.addEventListener("input", function () {
        update();
        trackToolUse("hepa_calculator");
      });
    });
    update();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      initToxinChecker();
      initAsphaltCalc();
      initHepaCalc();
    });
  } else {
    initToxinChecker();
    initAsphaltCalc();
    initHepaCalc();
  }
})();
