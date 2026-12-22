// Moravian Daily Texts page (shown on cccog.com/moravian inside an iframe).
//
// Nothing in this file needs to change when a new year is added: the list of
// available years comes from data/years.json, which is rebuilt automatically
// together with data/<year>.json. See README.md.
//
// The HTML this builds (tags, classes, ids, order) is the same as it has always
// been, so the page keeps its look inside the church website.

(function () {
    "use strict";

    var DATA_DIR = "data/";
    var BIBLE_LINK = "https://www.biblegateway.com/passage/?search=";
    var BIBLE_VERSION = "NIV";

    var availableYears = [];   // e.g. [2016, 2017, ...]
    var yearCache = {};        // year -> Promise of that year's data
    var current = null;        // the Date being shown (local time, midnight)

    // ---- dates ---------------------------------------------------------

    function startOfDay(date) {
        return new Date(date.getFullYear(), date.getMonth(), date.getDate());
    }

    function addDays(date, days) {
        return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
    }

    function dayOfYear(date) {
        var jan1 = new Date(date.getFullYear(), 0, 1);
        return Math.round((startOfDay(date) - jan1) / 86400000) + 1;
    }

    // yyyy-mm-dd in local time (toISOString would use UTC and be a day off in the evening)
    function toInputValue(date) {
        var m = String(date.getMonth() + 1).padStart(2, "0");
        var d = String(date.getDate()).padStart(2, "0");
        return date.getFullYear() + "-" + m + "-" + d;
    }

    function fromInputValue(value) {
        var parts = (value || "").split("-").map(Number);
        if (parts.length !== 3 || parts.some(isNaN)) return null;
        return new Date(parts[0], parts[1] - 1, parts[2]);
    }

    function firstDay() { return new Date(availableYears[0], 0, 1); }
    function lastDay() { return new Date(availableYears[availableYears.length - 1], 11, 31); }

    function isAvailable(date) {
        return availableYears.indexOf(date.getFullYear()) !== -1;
    }

    // ---- data ----------------------------------------------------------

    function getJson(url) {
        return fetch(url).then(function (response) {
            if (!response.ok) throw new Error(url + " returned " + response.status);
            return response.json();
        });
    }

    function loadYear(year) {
        if (!yearCache[year]) {
            yearCache[year] = getJson(DATA_DIR + year + ".json").catch(function (err) {
                delete yearCache[year];   // allow a retry later
                throw err;
            });
        }
        return yearCache[year];
    }

    // ---- building the page ---------------------------------------------

    function add(tag, text, className) {
        var el = document.createElement(tag);
        if (className) el.className = className;
        if (text !== undefined) appendText(el, text);
        document.body.appendChild(el);
        return el;
    }

    // Text may contain line breaks (hymn verses); show them as <br>.
    function appendText(el, text) {
        String(text).split("\n").forEach(function (line, i) {
            if (i > 0) el.appendChild(document.createElement("br"));
            el.appendChild(document.createTextNode(line));
        });
    }

    // Translations marked in the texts that BibleGateway has (others open in NIV).
    var VERSIONS = {
        NIV: "NIV", NKJV: "NKJV", KJV: "KJV", GNT: "GNT", NASB: "NASB", NASB1995: "NASB1995",
        ERV: "ERV", ESV: "ESV", NLT: "NLT", NRSV: "NRSVUE", NRSVUE: "NRSVUE", CEB: "CEB",
        RSV: "RSV", MSG: "MSG", AMP: "AMP", CEV: "CEV", TLB: "TLB", PHILLIPS: "PHILLIPS"
    };
    // Spelling mistakes that have appeared in the files.
    var BOOK_FIXES = { Hebrew: "Hebrews", Habbakuk: "Habakkuk" };

    // "Psalm 91:4 NKJV" -> link to Psalm 91:4 in the NKJV; "Luke 1 or Luke 2" -> both passages.
    function bibleLink(reference) {
        var version = BIBLE_VERSION;
        var search = reference
            .replace(/\s*\((?:adapted|alt\.?|paraphrased?)\)\s*$/i, "")
            .replace(/\s*\(?([A-Z]{2,6}(?:ue)?\d{0,4})(?:\/[A-Za-z\d]+)*\)?\s*$/, function (all, code) {
                var known = VERSIONS[code.toUpperCase()];
                if (known) version = known;
                return "";
            })
            .replace(/([A-Za-z])[:.]\s?(\d)/g, "$1 $2")   // typo "1 Peter:2:25" -> "1 Peter 2:25"
            .replace(/[\u2013\u2014]/g, "-")   // en/em dashes
            .replace(/\s+or\s+/g, "; ")
            .replace(/[†*]/g, "")
            .replace(/\b(Hebrew|Habbakuk)\b(?= \d)/g, function (word) { return BOOK_FIXES[word]; });
        return BIBLE_LINK + encodeURIComponent(search.trim()) + "&version=" + version;
    }

    function linkTo(reference) {
        var anchor = document.createElement("a");
        anchor.textContent = reference;
        anchor.setAttribute("href", bibleLink(reference));
        anchor.setAttribute("target", "_blank");
        anchor.setAttribute("rel", "noopener");
        return anchor;
    }

    // A paragraph of text whose closing Bible reference is a link.
    function addText(className, text, reference) {
        var p = document.createElement("p");
        p.className = className;
        var firstLineEnd = text.indexOf("\n") === -1 ? text.length : text.indexOf("\n");
        var at = reference ? text.lastIndexOf(reference, firstLineEnd - reference.length) : -1;
        if (at === -1) {
            appendText(p, text);
        } else {
            appendText(p, text.slice(0, at));
            p.appendChild(linkTo(reference));
            appendText(p, text.slice(at + reference.length));
        }
        document.body.appendChild(p);
        return p;
    }

    function readings(references) {
        references.forEach(function (reference) {
            var para = document.createElement("p");
            var span = document.createElement("span");
            span.appendChild(linkTo(reference));
            para.appendChild(span);
            para.appendChild(document.createTextNode("\t\t"));
            document.body.appendChild(para);
        });
    }

    var render = {
        dateVerse: function (item) {
            add("h2", "Daily Text - " + item[1], "dateVerse");
            add("h3", "Daily Scripture Lessons");
            readings(item.slice(2));
        },
        specialVerse: function (item) {
            add("h3", item[1]);
            readings(item.slice(2));
        },
        info: function (item) {
            if (item[1].length > 45) {
                var p = add("p", item[1], "info");
                p.appendChild(document.createElement("br"));
            } else {
                add("h2", item[1], "info");
            }
        },
        watchO: function (item) {
            add("h3", item[1]);
            addText("watchO", item[2], item[3]);
        },
        watchD: function (item) {
            add("h3", "Watchword For the Day", "watchD");
            addText("watchD", item[1], item[2]);
        },
        docT: function (item) {
            add("h3", "Doctrinal Text", "docT");
            addText("docT", item[1], item[2]);
        },
        prayer: function (item) {
            add("h3", "Prayer", "prayer");
            add("p", item[1], "prayer");
        }
    };

    function controls() {
        var div = document.createElement("div");

        var previous = document.createElement("button");
        previous.id = "previous";
        previous.textContent = "Previous";
        previous.onclick = function () { go(addDays(current, -1)); };

        var next = document.createElement("button");
        next.id = "next";
        next.textContent = "Next";
        next.onclick = function () { go(addDays(current, 1)); };

        var input = document.createElement("input");
        input.id = "input";
        input.type = "date";
        input.value = toInputValue(current);
        input.min = toInputValue(firstDay());
        input.max = toInputValue(lastDay());

        var search = document.createElement("button");
        search.id = "search";
        search.textContent = "Search";
        search.onclick = searchDate;

        previous.style.visibility = current > firstDay() ? "visible" : "hidden";
        next.style.visibility = current < lastDay() ? "visible" : "hidden";

        div.appendChild(previous);
        div.appendChild(next);
        div.appendChild(input);
        div.appendChild(search);
        document.body.appendChild(div);
    }

    function showDay(entries) {
        document.body.innerHTML = "";
        (entries || []).forEach(function (item) {
            if (render[item[0]]) render[item[0]](item);
        });
        controls();
    }

    function showMessage(text) {
        document.body.innerHTML = "";
        add("p", text);
        controls();
    }

    // ---- navigation ----------------------------------------------------

    function go(date) {
        if (!availableYears.length) return;
        date = startOfDay(date);
        if (date < firstDay()) date = firstDay();
        if (date > lastDay()) date = lastDay();
        show(date);
    }

    function show(date) {
        current = date;
        if (!isAvailable(date)) {
            showMessage("The daily texts for " + date.getFullYear() + " have not been added yet.");
            return;
        }
        loadYear(date.getFullYear()).then(function (data) {
            if (current !== date) return;   // the user has already moved on
            var entries = data[String(dayOfYear(date))];
            if (entries) showDay(entries);
            else showMessage("There is no daily text for this day.");
        }).catch(function (err) {
            console.error(err);
            if (current === date) showMessage("Sorry, the daily text could not be loaded. Please try again later.");
        });
    }

    function searchDate() {
        var input = document.getElementById("input");
        var date = input && fromInputValue(input.value);
        if (date) go(date);
    }

    document.addEventListener("keyup", function (event) {
        if (event.target && event.target.id === "input" && event.code !== "Enter" && event.code !== "NumpadEnter") {
            return;   // let the arrow keys work inside the date box
        }
        if (event.code === "ArrowRight") {
            event.preventDefault();
            go(addDays(current, 1));
        } else if (event.code === "ArrowLeft") {
            event.preventDefault();
            go(addDays(current, -1));
        } else if (event.code === "Enter" || event.code === "NumpadEnter") {
            event.preventDefault();
            searchDate();
        }
    });

    function start() {
        getJson(DATA_DIR + "years.json").then(function (index) {
            availableYears = index.years.slice().sort(function (a, b) { return a - b; });
            // Today is shown even when its year has not been added yet (with a message),
            // so that nobody is quietly shown an old day.
            show(startOfDay(new Date()));
        }).catch(function (err) {
            console.error(err);
            document.body.textContent = "Sorry, the daily text could not be loaded. Please try again later.";
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
