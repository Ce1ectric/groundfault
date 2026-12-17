# Test plan of groundfault-gui

Every case of this plan is automated: the last column names the test that
checks it, and `tests/test_testplan.py` makes sure that this table and the
tests stay in step (every test is listed here, every test listed exists).

## Running the plan

```bash
pip install -e ".[all]" -e "./gui[test]"      # from the repository root
python -m playwright install chromium          # once, for the browser cases
cd gui && python -m pytest                     # the whole plan
python -m pytest -m browser                    # only the browser cases
```

| Setting | Effect |
|---|---|
| `GROUNDFAULT_GUI_CHROMIUM=/path/to/chromium` | the browser cases use this Chromium instead of Playwright's own |
| `GROUNDFAULT_GUI_UPDATE_SCREENS=1` | the screenshots become the references of this platform |
| `GROUNDFAULT_GUI_GROUNDINSIGHT=/path/to/python` | a Python with groundinsight-gui: the look of both apps is compared (B-07) |

Without a Chromium the browser cases are skipped, and pytest says so. The
whole plan takes a few minutes; the workflows run on their demo data.

## Levels

1. **Units** (`test_units.py`, `test_forms.py`): numbers, folders, the
   command line, the texts of both languages, and the forms built from the
   settings of the workflows and the catalogue of their fields (label, unit,
   help text, editor).
2. **Simulated user** (`test_app.py`, `test_workflows.py`): NiceGUI's `User`
   drives the pages without a browser. Every table the GUI shows is compared
   with the library or with a run of the service layer `groundfault.api`
   with the same settings: the rows of each grid are the rows of the frame.
   The service layer itself is tested with the library (`tests/test_api*.py`
   at the repository root).
3. **Browser** (`test_browser.py`): the app runs as `python -m
   groundfault_gui` with the demo work folder, Playwright drives Chromium.
   Every browser case also fails when the page reports a JavaScript error,
   loads again or loses its connection.

## Cases

### Units, forms and the plan

| No. | Case | Expected | Test |
|---|---|---|---|
| U-01 | Examples in the docstrings of the GUI modules | all examples hold | `test_units.py::test_the_examples_of_the_docstrings` |
| U-02 | A number shown on a German and an English page | decimal comma or point, four significant digits, a dash for no value | `test_units.py::test_numbers_in_both_languages` |
| U-03 | A number typed with a comma, a point or an exponent | read as the number | `test_units.py::test_typed_numbers` |
| U-04 | A text that is no number (empty, thousands separator, word, infinite) | refused | `test_units.py::test_typed_text_that_is_no_number` |
| U-05 | A long column header | the column keeps the width of its longest word | `test_units.py::test_headers_keep_their_longest_word` |
| U-06 | The folder dialog lists a folder | folders and recordings, sorted; hidden entries and other files left out | `test_units.py::test_the_listing_of_a_folder` |
| U-07 | The path above the folder dialog | the folders up to the one shown; a missing folder starts at the next one that exists | `test_units.py::test_breadcrumbs_and_the_start_folder` |
| U-08 | Options on the command line | language, folder, port, browser; the app listens on 127.0.0.1; `--demo` and `--folder` exclude each other | `test_units.py::test_the_command_line` |
| U-09 | The texts of the GUI | every text in German and English | `test_units.py::test_both_languages_have_every_text` |
| U-10 | The rows of a table | numbers stay numbers, codes are translated, headers are the column labels of the library with the unit in words | `test_units.py::test_rows_keep_the_numbers_and_translate_the_codes` |
| U-11 | A column of numbers and words (an order and a sum row) | the cells are shown as they are, none as "Invalid Number" | `test_units.py::test_a_column_of_numbers_and_words_is_shown_as_it_is` |
| U-12 | A header that ends in a unit (`_Ohm`, `_A`, `_deg`, `_pct`) | the unit follows the name in words ("in Ω"); a name that only looks like a unit stays | `test_units.py::test_a_header_names_its_unit_in_words` |
| U-13 | A column with long cells under a short header | the column is as wide as its cells need, up to a limit; a wide table scrolls sideways | `test_units.py::test_a_column_is_as_wide_as_its_cells_need` |
| F-01 | The form of each workflow | every field of its settings has an editor, a label and a help text, in German and in English; no label names the variable of the notebook | `test_forms.py::test_every_field_has_an_editor_a_label_and_a_help_text_in_both_languages` |
| F-02 | The editor of a field | follows its type: switch, choice, number, whole number, text, list of values, range (two numbers), table, record | `test_forms.py::test_the_editor_follows_the_annotation` |
| F-03 | A field with named options | a choice of exactly these options | `test_forms.py::test_a_text_option_is_a_choice_of_its_values` |
| F-04 | The help text of a field of the library's settings | taken from the docstring of the settings, without markup | `test_forms.py::test_the_help_text_of_the_docstring` |
| F-05 | A value written into its input | in the language of the page: decimal comma or point, lists with semicolons, a run of orders as a range, words for the options | `test_forms.py::test_a_value_as_text` |
| F-06 | A NumPy value written into its input | written as a plain number | `test_forms.py::test_a_numpy_value_is_written_as_a_plain_literal` |
| F-07 | A text typed into an input | read as the value of the field, in either language | `test_forms.py::test_a_typed_text_as_value` |
| F-08 | A text that is no value of the field | refused with the reason, in words | `test_forms.py::test_a_text_that_is_no_value_names_the_reason` |
| F-09 | The defaults of every workflow | unchanged after writing them into the form and reading them back | `test_forms.py::test_the_defaults_survive_the_round_trip_through_the_texts` |
| F-10 | The fields that keep the notation of the notebook | only the fields for experts (alignment, intervals, stages, sensors, lost channels); their help says so | `test_forms.py::test_only_the_fields_for_experts_ask_for_the_notation_of_the_notebook` |
| F-11 | The options of a choice | each shown as a word of the language, none as the value of the notebook | `test_forms.py::test_every_option_is_shown_as_a_word_of_the_language` |
| F-12 | A list of values | read back in the container of the field (list or tuple) | `test_forms.py::test_a_list_of_values_keeps_its_container` |
| F-13 | A field with a unit | shown in the unit of the label (kV, MVA, %), read back in the unit of the library | `test_forms.py::test_the_units_are_scaled_for_reading` |
| F-14 | The range of a number | named in words and in the unit of the field | `test_forms.py::test_a_range_in_words_and_in_the_unit_of_the_field` |
| F-15 | A message of the library that names a setting | names the label of the form instead | `test_forms.py::test_a_message_of_the_library_names_the_labels_of_the_form` |
| P-01 | This plan | lists every test once, and only tests that exist | `test_testplan.py::test_the_plan_lists_every_test_once_and_no_other` |

### Pages (simulated user)

| No. | Case | Expected | Test |
|---|---|---|---|
| A-01 | The app starts without a work folder | the start page offers a work folder and the demo | `test_app.py::test_the_start_page_offers_a_work_folder_and_the_demo` |
| A-02 | Create the demo and open it | the demo campaign opens; its recordings are the library's | `test_app.py::test_the_demo_is_created_and_opened_with_its_recordings` |
| A-03 | Type a work folder and open it | the folder opens | `test_app.py::test_a_typed_work_folder_opens` |
| A-04 | Type a folder that does not exist | the page says that it was not found; the start page stays | `test_app.py::test_a_missing_folder_is_reported_and_the_start_page_stays` |
| A-05 | Choose a folder in the folder dialog | the folder shown is taken | `test_app.py::test_the_folder_dialog_takes_the_folder_shown` |
| A-06 | Start with `--folder` | the folder opens at once | `test_app.py::test_a_work_folder_given_at_the_start_opens_at_once` |
| A-07 | Close the work folder | back to the start page | `test_app.py::test_closing_the_work_folder_returns_to_the_start_page` |
| A-08 | Open a folder without campaigns | the page says so | `test_app.py::test_an_empty_work_folder_says_that_it_holds_no_campaign` |
| A-09 | Switch the language | page and tables in the other language, the numbers unchanged | `test_app.py::test_the_language_switch_translates_the_page_and_the_tables` |
| A-10 | Choose dark, light and system appearance | the page follows | `test_app.py::test_the_appearance_menu_switches_to_dark_and_back` |
| A-11 | The look of the page | the colours, layout and dark rules of groundinsight-gui | `test_app.py::test_the_page_has_the_look_of_the_family` |
| A-12 | A work folder with the demo campaign and a later one | the page starts in the demo campaign, with the forms filled | `test_app.py::test_the_demo_campaign_is_chosen_where_the_work_folder_has_it` |
| A-13 | Press "Open" without a path | the page says that a path is missing; the start page stays | `test_app.py::test_open_without_a_path_says_what_is_missing` |
| W-01 | The tabs of the workflows | one tab per workflow with its form (labels with units, groups, no label twice), its numbered steps (the notebook's ticked) and the demo values in the demo campaign | `test_workflows.py::test_every_workflow_has_a_tab_with_its_settings_and_steps` |
| W-02 | Evaluate the demo measurement | every table as the service layer computes it; the RMS figure drawn; the proposed steady state taken into its two inputs | `test_workflows.py::test_a_measurement_is_shown_as_the_service_layer_computed_it` |
| W-03 | Evaluate the demo campaign | every table as the service layer computes it | `test_workflows.py::test_a_campaign_is_shown_as_the_service_layer_computed_it` |
| W-04 | Forecast without an earth fault (V3) | every table as the service layer computes it | `test_workflows.py::test_the_forecast_without_a_fault_is_shown_as_the_service_layer_computed_it` |
| W-05 | Network model and forecast (V4 to V7) | every table as the service layer computes it | `test_workflows.py::test_the_network_model_is_shown_as_the_service_layer_computed_it` |
| W-06 | Double earth fault and saturated sensors | every table as the service layer computes it; the report figures shown as the library draws them | `test_workflows.py::test_an_evolving_fault_is_shown_with_its_svg_figures` |
| W-07 | A text that is no number in a number field | the reason at the input, the field named above the form; nothing runs | `test_workflows.py::test_a_text_that_is_no_number_is_shown_at_its_input_and_nothing_runs` |
| W-08 | Tick some steps, later others; change a setting | only the ticked steps run; a later step uses what the earlier ones found; other settings start a new evaluation | `test_workflows.py::test_only_the_ticked_steps_run_and_a_later_step_runs_on_what_they_found` |
| W-09 | Open and close the results of steps, run again, a step breaks off | a step is drawn when it is opened; open steps stay open; a step that broke off is open and names the error | `test_workflows.py::test_a_step_is_drawn_when_it_is_opened_and_stays_open_for_the_next_run` |
| W-10 | A step writes files | the files are listed, relative to the work folder | `test_workflows.py::test_the_files_a_step_writes_are_listed` |
| W-11 | Cancel a run | the run stops; no results | `test_workflows.py::test_a_run_can_be_cancelled` |
| W-12 | Press "Demo values" | the form holds the demo values again, also in ranges and tables | `test_workflows.py::test_the_demo_values_button_fills_the_form_again` |
| W-13 | Switch the language with typed values | the values stay, numbers in the new language, a text that is no value as typed | `test_workflows.py::test_what_was_typed_stays_when_the_language_changes` |
| W-14 | The demo values of every workflow | what the form shows in words, units and tables is read back as exactly the settings it was given | `test_workflows.py::test_the_demo_values_pass_through_every_form_unchanged` |
| W-15 | Run with a required field left empty | the field is marked and named; nothing runs | `test_workflows.py::test_a_required_field_left_empty_is_named_and_nothing_runs` |
| W-16 | Run with a recording that is not in the campaign | the page says so before the run; nothing runs | `test_workflows.py::test_a_recording_that_is_not_there_is_named_before_the_run` |
| W-17 | A number outside its range (a negative fault impedance, a quantile above 100 %) | refused at its field with the range in words, the group of the field opens; nothing runs | `test_workflows.py::test_a_number_outside_its_range_is_refused_at_its_field` |
| W-18 | A range with one value, or with its end before its start | refused at the range with the reason | `test_workflows.py::test_a_range_needs_both_values_in_their_order` |
| W-19 | Values per order (limits, impedances) | rows of a table: add and delete; an order twice or a row without its order is refused; R and X of an impedance in two columns | `test_workflows.py::test_values_per_order_are_rows_of_a_table` |
| W-20 | A list of records (the stages of a fault) | a table with one row per record; what has no column is kept | `test_workflows.py::test_a_list_of_records_is_a_table_and_keeps_what_has_no_column` |
| W-21 | Choose another recording | the fault impedance and the intervals known of it are taken into the form, and the page says so | `test_workflows.py::test_choosing_a_recording_takes_what_is_known_of_it` |
| W-22 | What is known of a recording | the fault impedance and the intervals of the measurement register, or of the demo; nothing where neither names it | `test_workflows.py::test_what_the_register_knows_of_a_recording` |
| W-23 | Change a setting after a run | the results are marked as those of other settings until the next run | `test_workflows.py::test_results_of_other_settings_are_marked` |
| W-24 | Press "All" and "None" above the steps | every step ticked, or none | `test_workflows.py::test_all_steps_are_ticked_or_cleared_at_once` |
| W-25 | A step breaks off | the reason as a sentence with the labels of the form; the name of the error only where it was not expected | `test_workflows.py::test_a_step_that_breaks_off_says_why_in_a_sentence` |

### Browser

| No. | Case | Expected | Test |
|---|---|---|---|
| B-01 | Show every tab | each draws its form in groups and its steps in rows and columns, the table of recordings covers nothing; screenshot per tab | `test_browser.py::test_every_tab_draws_without_errors` |
| B-02 | Close the work folder | the start page; screenshot | `test_browser.py::test_the_start_page_after_closing_the_folder` |
| B-03 | Evaluate the demo measurement, open a step, switch to dark | the last step with results is open and drawn, its tables cover nothing, a closed step is not drawn; Plotly draws; the figures follow the dark appearance | `test_browser.py::test_a_measurement_draws_its_figures_and_follows_the_dark_appearance` |
| B-04 | Evaluate the double earth fault, open its steps | the three report figures load as images; every table takes the height of its rows, nothing below it is covered | `test_browser.py::test_the_report_figures_of_a_double_earth_fault_arrive_as_images` |
| B-05 | Type a wrong number and run | the reason at the field, the field named in the message | `test_browser.py::test_a_wrong_entry_is_shown_at_its_field` |
| B-06 | A window 700 px wide | the page stays within the width of the window | `test_browser.py::test_a_narrow_window_keeps_the_page_within_its_width` |
| B-07 | groundinsight-gui and this app in one browser, the same window, light and dark | the same page, toolbar, title, buttons, language toggle and tabs (colours, fonts, sizes); skipped without groundinsight-gui | `test_browser.py::test_the_look_is_the_one_of_groundinsight` |
| B-08 | Point at a field | its help text appears above it, in words, with the name of the field in the notebook; screenshot | `test_browser.py::test_the_help_of_a_field_appears_when_the_mouse_points_at_it` |
| B-09 | Type a range as two numbers, a list with semicolons and a new row of a table, then run | the run uses the typed values; screenshot | `test_browser.py::test_typed_ranges_lists_and_table_rows_reach_the_evaluation` |

## Screenshots

The browser cases write these screenshots to `tests/screens/` (not under
version control). They are compared with the references of the platform in
`tests/screens/reference/<platform>/` where these exist; the look is
reviewed side by side with the screenshots of groundinsight-gui.

| Screenshot | Shows |
|---|---|
| `tab_recordings`, `tab_measurement`, `tab_campaign`, `tab_without_fault`, `tab_network_model`, `tab_evolving` | each tab before a run |
| `start_page` | the start page |
| `measurement_light`, `measurement_dark` | the RMS figure of the demo measurement, light and dark |
| `evolving_figures` | the stages of the double earth fault: table and report figure |
| `field_error` | a wrong entry at its field |
| `field_help` | the help text of a field |
| `typed_values` | a range, a list and a table row as typed |
| `narrow_measurement` | the measurement tab in a narrow window |

## Not covered

- The desktop window (`--native`, pywebview): it shows the same page as the
  browser, but is not started by the tests.
- Recordings of real campaigns: the tests use the demo data only, so that no
  measurement data is needed or stored.
- Browsers other than Chromium, and the rendering on macOS and Windows: the
  references are per platform and exist only where they were written.
- The look comparison B-07 in the CI: it needs groundinsight-gui, which the
  CI does not install; it runs where `GROUNDFAULT_GUI_GROUNDINSIGHT` is set.
