#pragma once

#include "SapiensPhysicsRuntimeAsset.h"

/**
 * Semantic alias for the common Human Asset container loader.
 *
 * The underlying validated binary format reader is shared with .sphys so
 * Appearance and Physics cannot drift into separate parsers.
 */
using FSapiensAppearanceRuntimeAsset = FSapiensPhysicsRuntimeAsset;
