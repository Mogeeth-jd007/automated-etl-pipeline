
"""
Configuration management for universal data validation.

Supports:
- Independently configurable validators
- Duplicate key configuration
- Numeric range configuration
- Date validation settings
- Dataset-specific validation overrides
- Global validation defaults for unseen datasets
"""

import math


# ============================================================
# DEFAULT VALIDATION CONFIGURATION
# ============================================================

DEFAULT_VALIDATION_CONFIG = {
    "missing_values": {"enabled": True},
    "duplicates": {"enabled": True},
    "identifiers": {"enabled": True},
    "conversion": {"enabled": True},
    "numeric": {"enabled": True},
    "dates": {"enabled": True},
    "contacts": {"enabled": True}
}


# ============================================================
# VALIDATION CONFIGURATION
# ============================================================

def validate_validation_config(config=None):
    """
    Validate universal data validation configuration.

    Missing settings default to enabled.

    Supported optional settings:

        duplicates:
            key_columns: list of unique-key columns

        numeric:
            ranges: column-specific minimum and maximum values

        dates:
            no_future_columns: columns that cannot contain
            dates later than the reference date.
    """

    if config is None:
        config = {}

    if not isinstance(config, dict):
        raise ValueError(
            "Universal validation configuration must be a dictionary."
        )

    unknown_keys = set(config) - set(DEFAULT_VALIDATION_CONFIG)

    if unknown_keys:
        raise ValueError(
            f"Unknown validation settings: {sorted(unknown_keys)}"
        )

    validated = {}

    for validator, defaults in DEFAULT_VALIDATION_CONFIG.items():

        supplied = config.get(validator, {})

        if not isinstance(supplied, dict):
            raise ValueError(
                f"Validation setting '{validator}' must be a dictionary."
            )

        allowed_options = {"enabled"}

        if validator == "duplicates":
            allowed_options.add("key_columns")

        if validator == "numeric":
            allowed_options.add("ranges")

        if validator == "dates":
            allowed_options.add("no_future_columns")

        unknown_options = set(supplied) - allowed_options

        if unknown_options:
            raise ValueError(
                f"Unknown options for '{validator}': "
                f"{sorted(unknown_options)}"
            )

        enabled = supplied.get(
            "enabled",
            defaults["enabled"]
        )

        if not isinstance(enabled, bool):
            raise ValueError(
                f"'{validator}.enabled' must be a boolean."
            )

        validated[validator] = {
            "enabled": enabled
        }

        # ----------------------------------------------------
        # DUPLICATE KEY CONFIGURATION
        # ----------------------------------------------------

        if validator == "duplicates" and "key_columns" in supplied:

            columns = supplied["key_columns"]

            if not isinstance(columns, list):
                raise ValueError(
                    "'duplicates.key_columns' must be a list."
                )

            if any(
                not isinstance(column, str) or not column.strip()
                for column in columns
            ):
                raise ValueError(
                    "'duplicates.key_columns' must contain "
                    "non-empty column names."
                )

            if len(columns) != len(set(columns)):
                raise ValueError(
                    "'duplicates.key_columns' cannot contain duplicates."
                )

            validated[validator]["key_columns"] = columns.copy()

        # ----------------------------------------------------
        # NUMERIC RANGE CONFIGURATION
        # ----------------------------------------------------

        if validator == "numeric" and "ranges" in supplied:

            ranges = supplied["ranges"]

            if not isinstance(ranges, dict):
                raise ValueError(
                    "'numeric.ranges' must be a dictionary."
                )

            validated_ranges = {}

            for column, bounds in ranges.items():

                if not isinstance(column, str) or not column.strip():
                    raise ValueError(
                        "Numeric range column names must be "
                        "non-empty strings."
                    )

                if not isinstance(bounds, dict):
                    raise ValueError(
                        f"Numeric range for '{column}' "
                        "must be a dictionary."
                    )

                unknown_bounds = set(bounds) - {"min", "max"}

                if unknown_bounds:
                    raise ValueError(
                        f"Unknown range options for '{column}': "
                        f"{sorted(unknown_bounds)}"
                    )

                if not bounds:
                    raise ValueError(
                        f"Numeric range for '{column}' must define "
                        "at least one boundary."
                    )

                validated_bounds = {}

                for bound_name, bound_value in bounds.items():

                    if (
                        isinstance(bound_value, bool)
                        or not isinstance(bound_value, (int, float))
                        or not math.isfinite(bound_value)
                    ):
                        raise ValueError(
                            f"Invalid numeric {bound_name} "
                            f"for column '{column}'."
                        )

                    validated_bounds[bound_name] = bound_value

                minimum = validated_bounds.get("min")
                maximum = validated_bounds.get("max")

                if (
                    minimum is not None
                    and maximum is not None
                    and minimum > maximum
                ):
                    raise ValueError(
                        f"Minimum exceeds maximum for column '{column}'."
                    )

                validated_ranges[column] = validated_bounds

            validated[validator]["ranges"] = validated_ranges

        # ----------------------------------------------------
        # DATE CONFIGURATION
        # ----------------------------------------------------

        if validator == "dates" and "no_future_columns" in supplied:

            columns = supplied["no_future_columns"]

            if not isinstance(columns, list):
                raise ValueError(
                    "'dates.no_future_columns' must be a list."
                )

            if any(
                not isinstance(column, str) or not column.strip()
                for column in columns
            ):
                raise ValueError(
                    "'dates.no_future_columns' must contain "
                    "non-empty column names."
                )

            if len(columns) != len(set(columns)):
                raise ValueError(
                    "'dates.no_future_columns' cannot contain duplicates."
                )

            validated[validator]["no_future_columns"] = columns.copy()

    return validated


# ============================================================
# DATASET-AWARE CONFIGURATION RESOLVER
# ============================================================



def resolve_dataset_validation_config(
    dataset_name=None,
    global_validation_config=None,
    dataset_profiles=None
):
    """
    Resolve validation configuration for an incoming dataset.

    Resolution priority:
        1. Global validation configuration.
        2. Dataset-specific validation overrides.
        3. Universal defaults for unspecified settings.

    Legacy dataset validation settings are not modified.
    """

    if dataset_profiles is None:
        dataset_profiles = {}

    if not isinstance(dataset_profiles, dict):
        raise ValueError(
            "Dataset profiles must be a dictionary."
        )

    # STEP 1: Validate global configuration and apply defaults.

    resolved = validate_validation_config(
        global_validation_config
    )

    # STEP 2: Unknown datasets use global defaults.

    if (
        dataset_name is None
        or dataset_name not in dataset_profiles
    ):
        return resolved

    # STEP 3: Retrieve registered dataset profile.

    dataset_profile = dataset_profiles[dataset_name]

    if not isinstance(dataset_profile, dict):
        raise ValueError(
            f"Dataset profile '{dataset_name}' "
            "must be a dictionary."
        )

    dataset_overrides = dataset_profile.get(
        "universal_validation",
        {}
    )

    if not isinstance(dataset_overrides, dict):
        raise ValueError(
            "Dataset universal_validation configuration "
            "must be a dictionary."
        )

    # STEP 4: Merge dataset-specific settings.

    for validator, settings in dataset_overrides.items():

        if not isinstance(settings, dict):
            raise ValueError(
                f"Dataset validation setting '{validator}' "
                "must be a dictionary."
            )

        existing = resolved.get(validator, {})

        merged_settings = {
            **existing,
            **settings
        }

        # Merge numeric ranges by column.
        # Dataset rules override matching global rules.

        if (
            validator == "numeric"
            and "ranges" in settings
            and "ranges" in existing
            and isinstance(settings["ranges"], dict)
            and isinstance(existing["ranges"], dict)
        ):

            merged_settings["ranges"] = {
                **existing["ranges"],
                **settings["ranges"]
            }

        resolved[validator] = merged_settings

    # STEP 5: Validate the final merged configuration.

    return validate_validation_config(resolved)

    """
    Resolve validation configuration for an incoming dataset.

    Resolution priority:
        1. Global validation configuration.
        2. Dataset-specific validation overrides.
        3. Universal defaults applied by validate_universal.

    Returns a sparse configuration so existing pipeline
    behaviour remains backward compatible.
    """

    if dataset_profiles is None:
        dataset_profiles = {}

    if not isinstance(dataset_profiles, dict):
        raise ValueError(
            "Dataset profiles must be a dictionary."
        )

    if global_validation_config is None:
        global_validation_config = {}

    # Validate global settings without expanding defaults.
    validate_validation_config(global_validation_config)

    resolved = {
        validator: settings.copy()
        for validator, settings in global_validation_config.items()
    }

    # Unknown datasets retain global settings.
    if (
        dataset_name is None
        or dataset_name not in dataset_profiles
    ):
        return resolved

    dataset_profile = dataset_profiles[dataset_name]

    if not isinstance(dataset_profile, dict):
        raise ValueError(
            f"Dataset profile '{dataset_name}' "
            "must be a dictionary."
        )

    dataset_overrides = dataset_profile.get(
        "universal_validation",
        {}
    )

    if not isinstance(dataset_overrides, dict):
        raise ValueError(
            "Dataset universal_validation configuration "
            "must be a dictionary."
        )

    # Validate dataset-specific settings.
    validate_validation_config(dataset_overrides)

    # Merge dataset-specific settings.
    for validator, settings in dataset_overrides.items():

        existing = resolved.get(validator, {})

        merged_settings = {
            **existing,
            **settings
        }

        # Merge numeric ranges by column.
        if (
            validator == "numeric"
            and "ranges" in settings
            and "ranges" in existing
        ):

            merged_settings["ranges"] = {
                **existing["ranges"],
                **settings["ranges"]
            }

        resolved[validator] = merged_settings

    # Validate the final configuration without replacing
    # its sparse structure with expanded defaults.
    validate_validation_config(resolved)

    return resolved

    """
    Resolve validation configuration for an incoming dataset.

    Resolution priority:

        1. Global validation configuration.
        2. Dataset-specific validation overrides.
        3. Universal defaults for unspecified settings.

    Dataset-specific settings must be stored under:

        datasets.<dataset_name>.universal_validation

    Unknown datasets automatically use global defaults.

    Existing legacy dataset validation settings are not modified.
    """

    if dataset_profiles is None:
        dataset_profiles = {}

    if not isinstance(dataset_profiles, dict):
        raise ValueError(
            "Dataset profiles must be a dictionary."
        )

    # STEP 1: Validate global configuration.

    resolved = validate_validation_config(
        global_validation_config
    )

    # STEP 2: Unknown datasets use global defaults.

    if (
        dataset_name is None
        or dataset_name not in dataset_profiles
    ):
        return resolved

    # STEP 3: Retrieve registered dataset profile.

    dataset_profile = dataset_profiles[dataset_name]

    if not isinstance(dataset_profile, dict):
        raise ValueError(
            f"Dataset profile '{dataset_name}' "
            "must be a dictionary."
        )

    dataset_overrides = dataset_profile.get(
        "universal_validation",
        {}
    )

    if not isinstance(dataset_overrides, dict):
        raise ValueError(
            "Dataset universal_validation configuration "
            "must be a dictionary."
        )

    # STEP 4: Merge dataset-specific settings.

    for validator, settings in dataset_overrides.items():

        if not isinstance(settings, dict):
            raise ValueError(
                f"Dataset validation setting '{validator}' "
                "must be a dictionary."
            )

        existing = resolved.get(validator, {})

        merged_settings = {
            **existing,
            **settings
        }

        # Merge numeric ranges by column.
        # Dataset rules override global rules for matching columns.

        if (
            validator == "numeric"
            and "ranges" in settings
            and "ranges" in existing
            and isinstance(settings["ranges"], dict)
            and isinstance(existing["ranges"], dict)
        ):

            merged_settings["ranges"] = {
                **existing["ranges"],
                **settings["ranges"]
            }

        resolved[validator] = merged_settings

    # STEP 5: Validate the final merged configuration.

    return validate_validation_config(resolved)
