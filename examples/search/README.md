# Why did the roses come back?

In the [walkthrough](https://nessamurmur.github.io/inkmosphere/#how), the
first search for “rose” takes longer than the second search for “rosemary”.
The search field still says “rosemary” when the first reply replaces the
list. Clearing the field can also leave a late reply on screen.

Try **Run example** in the third step. Switch to **After** and run it again.
Or type “rose” and clear the input while the lookup is pending. The
[demo](../../site/search.js) searches three plants locally. The delay is
intentional. This is a sample project for a coding agent, separate from the
Inkmosphere drawing engine.

[Before](before.mjs), every completed lookup updates the list.
[After](search.mjs), every input change gets a number, even an empty search.
A response can update the list only if it still has the newest number.
The lookup still finishes. This example does not cancel a network request.

## Reproduce the two tests

Run from the repository root with Node.js 24 or later. The
[tests](search.test.mjs) control promise resolution directly. They need
no browser, timers or packages.

```sh
node --test examples/search/search.test.mjs
```

For the failing case, run the same tests with the original function in a
temporary directory. Both assertions about late replies should fail.

```sh
work=$(mktemp -d)
cp examples/search/search.test.mjs "$work/"
sed 's/createOriginalSearch/createSearch/' examples/search/before.mjs > "$work/search.mjs"
node --test "$work/search.test.mjs"
```

See the [site guide](../../site/README.md) for the recording, browser
checks and offline build.
