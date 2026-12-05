"""Descriptive tables, artefacts and facts around the confirmatory decision run [D-101].

This package sits outside ``src/crn/decision`` and ``src/crn/stats`` on purpose:
those folders are hashed into the holdout seal and must not change. Nothing here
alters a confirmatory number. Each output re-presents a result of
``crn decision`` or adds a descriptive breakdown that is labelled as such, and
the runner checks that every number it recomputes equals the confirmatory output.
"""
