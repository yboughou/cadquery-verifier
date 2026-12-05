
* Units: mm and degrees. Round reported values to 3 decimal places.
* Script contract: the script must assign its final shape to `result`. Anything else is an error, not a guess.
* Versions: the fact sheet schema and the check library each have a version number. Every report records both, plus the CadQuery and OpenCASCADE versions.
* Determinism: no randomness anywhere in the verifier. If you sample points (for wall thickness), use a fixed grid or a fixed seed.
