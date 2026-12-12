/**
 * PlacementValidator.js
 * Validates placement configuration according to PLACEMENT_CONFIG.md rules
 */

class PlacementValidator {
  /**
   * Validate placement configuration
   * @param {Object} config - Full layer config
   * @returns {Object} { valid: boolean, errors: string[], warnings: string[] }
   */
  static validate(config) {
    const errors = [];
    const warnings = [];

    // Check mutual exclusivity: data+getPosition vs source+placement
    const hasDataPath = config.data && Array.isArray(config.data) && config.data.length > 0 && typeof config.getPosition === 'function';
    const hasSourcePath = config.source && config.placement;

    if (hasDataPath && hasSourcePath) {
      errors.push('Invalid config: Provide either `data`/`getPosition` or `source`/`placement`, not both.');
      return { valid: false, errors, warnings };
    }

    // If source is provided, validate placement config
    if (config.source) {
      if (!config.placement || !config.placement.strategy) {
        errors.push('Invalid placement: `placement.strategy` is required when `source` is provided.');
        return { valid: false, errors, warnings };
      }

      const placement = config.placement;
      const strategy = placement.strategy;

      // Validate strategy-specific requirements
      const strategyErrors = PlacementValidator._validateStrategy(strategy, placement);
      errors.push(...strategyErrors);

      // Validate spacing if present
      if (placement.spacing) {
        const spacingErrors = PlacementValidator._validateSpacing(placement.spacing);
        errors.push(...spacingErrors);
      }

      // Validate numeric bounds
      if (placement.maxPerFeature !== undefined) {
        if (!Number.isInteger(placement.maxPerFeature) || placement.maxPerFeature < 1) {
          errors.push(`Invalid value: \`maxPerFeature\` must be an integer >= 1.`);
        } else if (placement.maxPerFeature > 10000) {
          warnings.push(`Performance warning: \`maxPerFeature\` is very high (${placement.maxPerFeature}). Consider reducing for better performance.`);
        }
      }

      if (placement.minArea !== undefined && (placement.minArea < 0 || !isFinite(placement.minArea))) {
        errors.push(`Invalid value: \`minArea\` must be >= 0 (units: m²).`);
      }

      if (placement.minLength !== undefined && (placement.minLength < 0 || !isFinite(placement.minLength))) {
        errors.push(`Invalid value: \`minLength\` must be >= 0 (units: meters).`);
      }

      if (placement.jitterPixels !== undefined && (placement.jitterPixels < 0 || !isFinite(placement.jitterPixels))) {
        errors.push(`Invalid value: \`jitterPixels\` must be >= 0.`);
      }

      if (config.anchorSizePixels != null) {
        if (typeof config.anchorSizePixels !== 'number' || !isFinite(config.anchorSizePixels) || config.anchorSizePixels <= 0) {
          errors.push(`Invalid value: \`anchorSizePixels\` must be a finite number > 0.`);
        }
      }

      // Validate partition
      if (placement.partition && !['union', 'per-part'].includes(placement.partition)) {
        errors.push(`Invalid partition: must be 'union' or 'per-part'.`);
      }

      // Double aggregation safeguard
      if (strategy === 'grid-screen' && config.renderMode === 'screen-grid') {
        warnings.push('Placement \'grid-screen\' with renderMode \'screen-grid\' may double-aggregate. Consider using renderMode \'feature-anchors\' instead.');
      }

      // Validate renderMode
      if (config.renderMode && !['screen-grid', 'feature-anchors'].includes(config.renderMode)) {
        errors.push(`Invalid renderMode: must be 'screen-grid' or 'feature-anchors'.`);
      }
    }

    // Validate source structure if provided
    if (config.source) {
      const sourceErrors = PlacementValidator._validateSource(config.source);
      errors.push(...sourceErrors);
    }

    return {
      valid: errors.length === 0,
      errors,
      warnings
    };
  }

  /**
   * Validate strategy-specific requirements
   * @private
   */
  static _validateStrategy(strategy, placement) {
    const errors = [];
    const validStrategies = ['point', 'centroid', 'polylabel', 'line-sample', 'grid-geo', 'grid-screen'];

    if (!validStrategies.includes(strategy)) {
      errors.push(`Invalid strategy: '${strategy}'. Must be one of: ${validStrategies.join(', ')}.`);
      return errors;
    }

    // Strategy-specific validation
    switch (strategy) {
      case 'line-sample':
      case 'grid-geo':
      case 'grid-screen':
        if (!placement.spacing) {
          errors.push(`Invalid placement: \`spacing\` is required for strategy '${strategy}'.`);
        }
        break;
      case 'grid-geo':
        if (placement.spacing && !placement.spacing.meters) {
          errors.push(`Invalid placement: strategy 'grid-geo' requires \`spacing: { meters: number }\`.`);
        }
        break;
      case 'grid-screen':
        if (placement.spacing && !placement.spacing.pixels) {
          errors.push(`Invalid placement: strategy 'grid-screen' requires \`spacing: { pixels: number }\`.`);
        }
        break;
    }

    return errors;
  }

  /**
   * Validate spacing configuration
   * @private
   */
  static _validateSpacing(spacing) {
    const errors = [];

    if (typeof spacing !== 'object' || spacing === null) {
      errors.push('Invalid spacing: must be an object with `{ meters: number }` or `{ pixels: number }`.');
      return errors;
    }

    const hasMeters = 'meters' in spacing;
    const hasPixels = 'pixels' in spacing;

    if (!hasMeters && !hasPixels) {
      errors.push('Invalid spacing: Specify exactly one of `{ meters }` or `{ pixels }`.');
      return errors;
    }

    if (hasMeters && hasPixels) {
      errors.push('Invalid spacing: Specify exactly one of `{ meters }` or `{ pixels }`, not both.');
      return errors;
    }

    const value = hasMeters ? spacing.meters : spacing.pixels;
    if (typeof value !== 'number' || !isFinite(value) || value <= 0) {
      errors.push(`Invalid spacing: value must be a finite positive number.`);
    }

    return errors;
  }

  /**
   * Validate source GeoJSON structure
   * @private
   */
  static _validateSource(source) {
    const errors = [];

    // Check if it's FeatureCollection or array of Features
    if (source.type === 'FeatureCollection') {
      if (!Array.isArray(source.features)) {
        errors.push('Invalid source: FeatureCollection must have a `features` array.');
        return errors;
      }
    } else if (Array.isArray(source)) {
      // Array of features - validate each
      source.forEach((feature, i) => {
        if (!feature || feature.type !== 'Feature') {
          errors.push(`Invalid source: item at index ${i} is not a GeoJSON Feature.`);
        }
      });
    } else if (source.type === 'Feature') ; else {
      errors.push('Invalid source: must be a GeoJSON FeatureCollection, Feature, or array of Features.');
    }

    return errors;
  }

  /**
   * Normalize source to array of features
   * @param {Object} source - GeoJSON source
   * @returns {Array} Array of features
   */
  static normalizeSource(source) {
    if (source.type === 'FeatureCollection') {
      return source.features || [];
    } else if (Array.isArray(source)) {
      return source;
    } else if (source.type === 'Feature') {
      return [source];
    } else {
      return [];
    }
  }

  /**
   * Get default placement config for a strategy
   * @param {string} strategy - Placement strategy
   * @returns {Object} Default config
   */
  static getDefaultPlacementConfig(strategy) {
    const defaults = {
      strategy,
      partition: 'union',
      maxPerFeature: undefined,
      minArea: undefined,
      minLength: undefined,
      jitterPixels: undefined,
      zoomAdaptive: false,
    };

    // Strategy-specific defaults
    switch (strategy) {
      case 'line-sample':
        defaults.spacing = { meters: 200 };
        defaults.zoomAdaptive = true;
        break;
      case 'grid-geo':
        defaults.spacing = { meters: 500 };
        defaults.maxPerFeature = 1000;
        break;
      case 'grid-screen':
        defaults.spacing = { pixels: 50 };
        defaults.maxPerFeature = 500;
        break;
    }

    return defaults;
  }
}

/**
 * Logger.js
 * Lightweight logging wrapper that can be enabled via `setDebug(true)`.
 * - `log` and `warn` are emitted only when debug is enabled.
 * - `error` is always emitted.
 */

const _state = { debug: false };

function setDebug(enabled) {
  _state.debug = !!enabled;
}

const Logger = {
  log: (...args) => {
    if (_state.debug) {
      // eslint-disable-next-line no-console
      console.log(...args);
    }
  },
  warn: (...args) => {
    if (_state.debug) {
      // eslint-disable-next-line no-console
      console.warn(...args);
    }
  },
  error: (...args) => {
    // Errors are always shown
    // eslint-disable-next-line no-console
    console.error(...args);
  }
};

/**
 * ConfigManager.js
 * Centralized configuration management with defaults
 */


class ConfigManager {
  // Keep track of emitted warnings to avoid noisy repeated logs
  static _emittedWarnings = new Set();

  static _warnOnce(message) {
    if (!ConfigManager._emittedWarnings.has(message)) {
      Logger.warn(`ConfigManager: ${message}`);
      ConfigManager._emittedWarnings.add(message);
    }
  }

  static DEFAULT_CONFIG = {
    id: 'screen-grid-layer',
    data: [],
    getPosition: (d) => d.coordinates,
    getWeight: (d) => 1,
    cellSizePixels: 50,
    colorScale: (v) => [255 * v, 100, 200, 200],
    onAggregate: null,
    onAfterAggregate: null, // Hook for post-aggregation (multivariate calculations)
    onHover: null,
    onClick: null,
    onDrawCell: null,
    enableGlyphs: false,
    // When true (default), moving the cursor into a new cell triggers a repaint
    // so a glyph that reads `isHovered` can redraw its highlight. Set false for
    // dense glyph maps that don't highlight on hover, to avoid a full-canvas
    // redraw on every mouse move (onHover callbacks still fire).
    hoverRepaint: true,
    glyphSize: 0.8,
    adaptiveCellSize: false,
    minCellSize: 20,
    maxCellSize: 100,
    zoomBasedSize: false,
    enabled: true,
    // Aggregation mode configuration
    aggregationMode: 'screen-grid', // 'screen-grid' | 'screen-hex' | 'map-h3' | string (custom)
    aggregationModeConfig: {}, // Mode-specific configuration
    // Per-cell aggregation: 'sum' | 'mean' | 'count' | 'max' | 'min' | custom fn (default: sum)
    aggregationFunction: null,
    // Normalization for rendering: 'max-local' | 'max-global' | 'z-score' | 'percentile' | custom fn (default: max-local)
    normalizationFunction: null,
    // Extra context merged into the normalization stats (e.g. { globalMax: 500 })
    normalizationContext: {},
    // Geometry placement configuration (Option B)
    source: null, // GeoJSON FeatureCollection, Feature, or array of Features
    placement: null, // Placement configuration object
    renderMode: 'screen-grid', // 'screen-grid' | 'feature-anchors'
    anchorSizePixels: null, // Auto-calculated if null, based on cellSizePixels * glyphSize
    // When true, emit verbose internal debug logs (disabled by default)
    debugLogs: false,
  };

  /**
   * Create configuration from user options merged with defaults
   * @param {Object} options - User-provided configuration
   * @returns {Object} Merged configuration
   */
  static create(options = {}) {
    const config = {
      ...ConfigManager.DEFAULT_CONFIG,
      ...options,
    };

    // Validate placement configuration
    const validation = PlacementValidator.validate(config);
    if (!validation.valid) {
      const errorMsg = `ConfigManager: Invalid configuration:\n${validation.errors.join('\n')}`;
      Logger.error(errorMsg);
      throw new Error(errorMsg);
    }

    // Emit warnings once per session to avoid noisy repeated logs
    if (validation.warnings.length > 0) {
      validation.warnings.forEach(warning => {
        ConfigManager._warnOnce(warning);
      });
    }

    // Auto-switch renderMode for grid-screen strategy to avoid double aggregation
    if (config.placement?.strategy === 'grid-screen' && config.renderMode === 'screen-grid') {
      ConfigManager._warnOnce("Auto-switching renderMode to 'feature-anchors' for grid-screen strategy to avoid double aggregation.");
      config.renderMode = 'feature-anchors';
    }

    // Auto-calculate anchorSizePixels if not provided and in feature-anchors mode
    if (config.renderMode === 'feature-anchors' && config.anchorSizePixels === null) {
      config.anchorSizePixels = Math.round(config.cellSizePixels * config.glyphSize * 0.9);
    }

    // Set global debug based on config
    setDebug(config.debugLogs);

    return config;
  }

  /**
   * Update configuration with partial options
   * @param {Object} config - Current configuration
   * @param {Object} updates - Partial configuration updates
   * @returns {Object} Updated configuration
   */
  static update(config, updates = {}) {
    const updated = {
      ...config,
      ...updates,
    };

    // Validate updated configuration
    const validation = PlacementValidator.validate(updated);
    if (!validation.valid) {
      const errorMsg = `ConfigManager: Invalid configuration update:\n${validation.errors.join('\n')}`;
      Logger.error(errorMsg);
      throw new Error(errorMsg);
    }

    // Emit warnings once per session
    if (validation.warnings.length > 0) {
      validation.warnings.forEach(warning => {
        ConfigManager._warnOnce(warning);
      });
    }

    // Auto-switch renderMode for grid-screen strategy (deduped warning)
    if (updated.placement?.strategy === 'grid-screen' && updated.renderMode === 'screen-grid') {
      ConfigManager._warnOnce("Auto-switching renderMode to 'feature-anchors' for grid-screen strategy.");
      updated.renderMode = 'feature-anchors';
    }

    // Auto-calculate anchorSizePixels if needed
    if (updated.renderMode === 'feature-anchors' && updated.anchorSizePixels === null) {
      updated.anchorSizePixels = Math.round(updated.cellSizePixels * updated.glyphSize * 0.9);
    }

    // Update global debug flag when config is updated
    setDebug(updated.debugLogs);

    return updated;
  }

  /**
   * Validate configuration structure
   * @param {Object} config - Configuration to validate
   * @returns {boolean} True if valid
   */
  static isValid(config) {
    if (!config || typeof config !== 'object') {
      return false;
    }

    // Check cellSizePixels
    if (typeof config.cellSizePixels !== 'number' || config.cellSizePixels <= 0) {
      return false;
    }

    // Check if using data path (legacy)
    const hasDataPath = config.data && Array.isArray(config.data) && 
                       typeof config.getPosition === 'function' &&
                       typeof config.getWeight === 'function';

    // Check if using source path (new)
    const hasSourcePath = config.source && config.placement;

    // Must have one or the other (mutual exclusivity checked by PlacementValidator)
    if (!hasDataPath && !hasSourcePath) {
      // Allow empty data array for initialization
      if (Array.isArray(config.data) && (!config.source || !config.placement)) {
        return true; // Valid empty state
      }
      return false;
    }

    // Use PlacementValidator for full validation
    const validation = PlacementValidator.validate(config);
    return validation.valid;
  }
}

/**
 * AggregationFunctionRegistry.js
 * Registry for aggregation functions (sum, mean, count, etc.)
 * Allows users to provide custom aggregation functions or use built-in ones
 */

const _registry$3 = new Map();

const AggregationFunctionRegistry = {
  /**
   * Register an aggregation function
   * @param {string} name - Function name
   * @param {Function} fn - Aggregation function: (cellDataArray) => number | object
   * @param {Object} options - { overwrite: false }
   */
  register(name, fn, { overwrite = false } = {}) {
    if (!name || typeof name !== 'string') {
      throw new Error('AggregationFunctionRegistry.register: name must be a non-empty string');
    }
    if (!fn || typeof fn !== 'function') {
      throw new Error('AggregationFunctionRegistry.register: fn must be a function');
    }
    if (_registry$3.has(name) && !overwrite) {
      throw new Error(`AggregationFunctionRegistry: function "${name}" already exists`);
    }
    _registry$3.set(name, fn);
  },

  /**
   * Get an aggregation function by name
   * @param {string} name - Function name
   * @returns {Function|null} Aggregation function or null if not found
   */
  get(name) {
    if (typeof name === 'function') {
      // Allow direct function passing
      return name;
    }
    return _registry$3.get(name) || null;
  },

  /**
   * Check if a function exists
   * @param {string} name - Function name
   * @returns {boolean}
   */
  has(name) {
    return _registry$3.has(name);
  },

  /**
   * List all registered function names
   * @returns {Array<string>}
   */
  list() {
    return Array.from(_registry$3.keys());
  },

  /**
   * Unregister a function
   * @param {string} name - Function name
   * @returns {boolean} True if removed
   */
  unregister(name) {
    return _registry$3.delete(name);
  },

  /**
   * Clear all registered functions
   */
  clear() {
    _registry$3.clear();
  },
};

/**
 * SumAggregation.js
 * Sum aggregation function (default)
 * Returns the sum of all weights in a cell
 */

/**
 * Sum aggregation function
 * @param {Array} cellData - Array of {data, weight, projectedX, projectedY}
 * @returns {number} Sum of all weights
 */
function sumAggregation(cellData) {
  if (!cellData || cellData.length === 0) {
    return 0;
  }
  return cellData.reduce((sum, item) => sum + (item.weight || 0), 0);
}

/**
 * MeanAggregation.js
 * Mean/average aggregation function
 * Returns the average of all weights in a cell
 */

/**
 * Mean aggregation function
 * @param {Array} cellData - Array of {data, weight, projectedX, projectedY}
 * @returns {number} Average of all weights
 */
function meanAggregation(cellData) {
  if (!cellData || cellData.length === 0) {
    return 0;
  }
  const sum = cellData.reduce((sum, item) => sum + (item.weight || 0), 0);
  return sum / cellData.length;
}

/**
 * CountAggregation.js
 * Count aggregation function
 * Returns the number of points in a cell
 */

/**
 * Count aggregation function
 * @param {Array} cellData - Array of {data, weight, projectedX, projectedY}
 * @returns {number} Number of points in the cell
 */
function countAggregation(cellData) {
  if (!cellData || cellData.length === 0) {
    return 0;
  }
  return cellData.length;
}

/**
 * MaxAggregation.js
 * Maximum aggregation function
 * Returns the maximum weight value in a cell
 */

/**
 * Max aggregation function
 * @param {Array} cellData - Array of {data, weight, projectedX, projectedY}
 * @returns {number} Maximum weight value
 */
function maxAggregation(cellData) {
  if (!cellData || cellData.length === 0) {
    return 0;
  }
  return Math.max(...cellData.map(item => item.weight || 0));
}

/**
 * MinAggregation.js
 * Minimum aggregation function
 * Returns the minimum weight value in a cell
 */

/**
 * Min aggregation function
 * @param {Array} cellData - Array of {data, weight, projectedX, projectedY}
 * @returns {number} Minimum weight value
 */
function minAggregation(cellData) {
  if (!cellData || cellData.length === 0) {
    return 0;
  }
  return Math.min(...cellData.map(item => item.weight || 0));
}

/**
 * Aggregation Functions Index
 * Registers all built-in aggregation functions
 */


// Export convenience object with all built-in functions
const AggregationFunctions = {
  sum: sumAggregation,
  mean: meanAggregation,
  count: countAggregation,
  max: maxAggregation,
  min: minAggregation,
};

// Register built-in functions
function _registerBuiltins$3() {
  AggregationFunctionRegistry.register('sum', sumAggregation);
  AggregationFunctionRegistry.register('mean', meanAggregation);
  AggregationFunctionRegistry.register('count', countAggregation);
  AggregationFunctionRegistry.register('max', maxAggregation);
  AggregationFunctionRegistry.register('min', minAggregation);
}

_registerBuiltins$3();

/**
 * SemanticCellSummarizer.js
 * Builds first-class analytical cell objects from aggregated screen cells.
 */

class SemanticCellSummarizer {
  static summarizeGrid({
    grid,
    cellData,
    customData = [],
    cols,
    rows,
    width,
    height,
    cellSizePixels,
    aggregationMode = 'screen-grid',
    normalizationFunction = 'max-local',
    zoomLevel = null
  }) {
    const cells = new Array(grid.length).fill(null);
    const populatedCells = [];

    // `comparability` and `viewport` are identical for every cell in a single
    // aggregation, so build them once and share the references (this loop runs
    // per frame; per-cell object churn here is a measurable hot-path cost).
    const comparability = comparabilityFor(aggregationMode, normalizationFunction);
    const viewport = { width, height };

    for (let idx = 0; idx < grid.length; idx += 1) {
      const records = cellData[idx] || [];
      if (!records.length && !hasValue(grid[idx])) continue;

      const col = cols ? idx % cols : 0;
      const row = cols ? Math.floor(idx / cols) : idx;
      const x = col * cellSizePixels;
      const y = row * cellSizePixels;
      const cell = SemanticCellSummarizer.createCell({
        index: idx,
        value: grid[idx],
        records,
        custom: customData[idx],
        spatial: {
          type: 'screen-cell',
          aggregationMode,
          col,
          row,
          bounds: { x, y, width: cellSizePixels, height: cellSizePixels },
          centroid: { x: x + cellSizePixels / 2, y: y + cellSizePixels / 2 },
          zoom: zoomLevel,
          cellSizePixels,
          viewport
        },
        comparability
      });
      cells[idx] = cell;
      populatedCells.push(cell);
    }

    return { cells, populatedCells };
  }

  static summarizeHex({
    grid,
    cellData,
    customData = [],
    hexCoords,
    hexRadius,
    width,
    height,
    aggregationMode = 'screen-hex',
    normalizationFunction = 'max-local',
    zoomLevel = null
  }) {
    const cells = new Array(grid.length).fill(null);
    const populatedCells = [];

    // Shared per-aggregation references (see summarizeGrid).
    const comparability = comparabilityFor(aggregationMode, normalizationFunction);
    const viewport = { width, height };
    const hexDiameter = hexRadius * 2;

    for (let idx = 0; idx < grid.length; idx += 1) {
      const records = cellData[idx] || [];
      if (!records.length && !hasValue(grid[idx])) continue;

      const coords = hexCoords[idx];
      const centroid = {
        x: hexRadius * (Math.sqrt(3) * coords.q + Math.sqrt(3) / 2 * coords.r),
        y: hexRadius * (3 / 2 * coords.r)
      };
      const cell = SemanticCellSummarizer.createCell({
        index: idx,
        value: grid[idx],
        records,
        custom: customData[idx],
        spatial: {
          type: 'screen-hex',
          aggregationMode,
          hexCoords: coords,
          bounds: {
            x: centroid.x - hexRadius,
            y: centroid.y - hexRadius,
            width: hexDiameter,
            height: hexDiameter
          },
          centroid,
          zoom: zoomLevel,
          cellSizePixels: hexDiameter,
          viewport
        },
        comparability
      });
      cells[idx] = cell;
      populatedCells.push(cell);
    }

    return { cells, populatedCells };
  }

  static createCell({ index, value, records, custom = null, spatial, comparability }) {
    return new SemanticCell(index, value, records, custom, spatial, comparability);
  }

  /**
   * Build a single semantic cell for `idx` without summarizing the rest of the
   * grid. Used by point queries (hover/click) so that asking "what's under the
   * cursor" costs O(records in that one cell), not O(populated cells in the
   * whole grid).
   * @param {Object} result - Aggregation result (grid mode or hex mode)
   * @param {number} idx - Cell index into `result.grid`/`result.cellData`
   * @param {Object} options - {aggregationMode, normalizationFunction, zoomLevel}
   * @returns {SemanticCell|null}
   */
  static cellAt(result, idx, options = {}) {
    if (idx === undefined || idx === null || idx < 0 || idx >= result.grid.length) {
      return null;
    }

    const records = (result.cellData && result.cellData[idx]) || [];
    if (!records.length && !hasValue(result.grid[idx])) return null;

    const isHex = result.type === 'hex' || Array.isArray(result.hexCoords);
    const aggregationMode = options.aggregationMode || (isHex ? 'screen-hex' : 'screen-grid');
    const normalizationFunction = options.normalizationFunction || 'max-local';
    const comparability = comparabilityFor(aggregationMode, normalizationFunction);
    const custom = (result.customData && result.customData[idx]) ?? null;

    if (isHex) {
      const { hexRadius, width, height, hexCoords } = result;
      const coords = hexCoords[idx];
      const centroid = {
        x: hexRadius * (Math.sqrt(3) * coords.q + Math.sqrt(3) / 2 * coords.r),
        y: hexRadius * (3 / 2 * coords.r)
      };
      const hexDiameter = hexRadius * 2;
      return SemanticCellSummarizer.createCell({
        index: idx,
        value: result.grid[idx],
        records,
        custom,
        spatial: {
          type: 'screen-hex',
          aggregationMode,
          hexCoords: coords,
          bounds: { x: centroid.x - hexRadius, y: centroid.y - hexRadius, width: hexDiameter, height: hexDiameter },
          centroid,
          zoom: options.zoomLevel ?? null,
          cellSizePixels: hexDiameter,
          viewport: { width, height }
        },
        comparability
      });
    }

    const { cols, cellSizePixels, width, height } = result;
    const col = cols ? idx % cols : 0;
    const row = cols ? Math.floor(idx / cols) : idx;
    const x = col * cellSizePixels;
    const y = row * cellSizePixels;
    return SemanticCellSummarizer.createCell({
      index: idx,
      value: result.grid[idx],
      records,
      custom,
      spatial: {
        type: 'screen-cell',
        aggregationMode,
        col,
        row,
        bounds: { x, y, width: cellSizePixels, height: cellSizePixels },
        centroid: { x: x + cellSizePixels / 2, y: y + cellSizePixels / 2 },
        zoom: options.zoomLevel ?? null,
        cellSizePixels,
        viewport: { width, height }
      },
      comparability
    });
  }

  /**
   * Attach `cells`, `populatedCells`, and `cellSemantics` to an aggregation
   * result as lazy, memoised getters. The full semantic array is only built the
   * first time one of these is read, so the render loop (which reads `grid`/
   * `cellData` for the default colour path) pays no per-frame cost unless a
   * consumer — a custom glyph callback, hover query, or inspector — asks for it.
   *
   * Also attaches `cellAt(idx)`, a per-cell lazy accessor for point queries
   * (hover/click): it builds only the requested cell instead of summarizing
   * the whole grid, and defers to the full array if that was already computed
   * this frame (e.g. because glyph rendering triggered it first).
   *
   * @param {Object} result - Aggregation result (grid mode or hex mode)
   * @param {Object} options - {aggregationMode, normalizationFunction, zoomLevel}
   * @returns {Object} The same result object, augmented with lazy accessors
   */
  static attachLazy(result, options = {}) {
    let computed;
    const compute = () => {
      if (computed === undefined) {
        const isHex = result.type === 'hex' || Array.isArray(result.hexCoords);
        computed = isHex
          ? SemanticCellSummarizer.summarizeHex({ ...result, ...options })
          : SemanticCellSummarizer.summarizeGrid({ ...result, ...options });
      }
      return computed;
    };

    const cellCache = new Map();
    const cellAt = (idx) => {
      if (computed !== undefined) return computed.cells[idx];
      if (!cellCache.has(idx)) {
        cellCache.set(idx, SemanticCellSummarizer.cellAt(result, idx, options));
      }
      return cellCache.get(idx);
    };

    Object.defineProperty(result, 'cells', {
      enumerable: false, configurable: true, get() { return compute().cells; }
    });
    Object.defineProperty(result, 'cellSemantics', {
      enumerable: false, configurable: true, get() { return compute().cells; }
    });
    Object.defineProperty(result, 'populatedCells', {
      enumerable: false, configurable: true, get() { return compute().populatedCells; }
    });
    Object.defineProperty(result, 'cellAt', {
      enumerable: false, configurable: true, value: cellAt
    });

    return result;
  }
}

/**
 * A single analytical cell. Data facets are plain own properties (cheap to
 * construct in the per-frame summarize loop). The two EXPENSIVE facets —
 * `measures` and `reliability` — are prototype getters, so:
 *   - constructing a cell costs no more than a plain object (no per-cell
 *     `Object.defineProperty`, which profiling showed dominates the glyph path);
 *   - `{...cell}`/`Object.assign` do NOT trigger them (they are not own props),
 *     so spreading a cell never forces the field statistics;
 *   - they are computed once, on first read, and memoised via a non-enumerable
 *     cache prop so nothing (spread, JSON) leaks internal state.
 * Consumers that need these facets to survive a copy must inherit from the cell
 * (e.g. `Object.create(cell)`) rather than spread it — see Renderer/CellQueryEngine.
 */
class SemanticCell {
  constructor(index, value, records, custom, spatial, comparability) {
    this.index = index;
    this.id = `${spatial.type}:${index}`;
    this.value = value;
    this.spatial = spatial;
    this.records = {
      count: records.length,
      denominator: records.length,
      rawRefs: records
    };
    this.comparability = comparability;
    this.custom = custom;
    // Legacy aliases kept during the migration window.
    this.cellData = records;
    this.customData = custom;
    this.cellSize = spatial.cellSizePixels;
    this.glyphRadius = spatial.cellSizePixels * 0.4;
    this.col = spatial.col;
    this.row = spatial.row;
    this.x = spatial.bounds ? spatial.bounds.x : undefined;
    this.y = spatial.bounds ? spatial.bounds.y : undefined;
    this.center = spatial.centroid;
    this.hexCoords = spatial.hexCoords;
    // Per-draw fields populated by the renderer just before invoking onDrawCell.
    // Pre-declared here so the object shape stays monomorphic (the renderer
    // assigns these directly onto the cell instead of allocating a wrapper per
    // glyph — Object.create/spread per glyph was the dominant glyph-path cost).
    this.normalizedValue = undefined;
    this.zoomLevel = spatial.zoom;
    this.isHovered = false;
    this.grid = undefined;
  }

  /**
   * Populate the per-draw fields the glyph callback expects, in place. Returns
   * `this` so the renderer can pass the cell directly to `onDrawCell` with no
   * allocation. Safe because cells are rebuilt every frame and drawn once.
   */
  withRenderState(normalizedValue, glyphRadius, isHovered, grid, zoomLevel) {
    this.normalizedValue = normalizedValue;
    this.glyphRadius = glyphRadius;
    this.isHovered = isHovered;
    this.grid = grid;
    if (zoomLevel !== undefined) this.zoomLevel = zoomLevel;
    return this;
  }

  get measures() {
    if (this.__measures === undefined) {
      const m = summarizeMeasures(this.records.rawRefs);
      // Non-enumerable so it never leaks via spread/JSON. Written on first read
      // only, so the common (never-read) case pays nothing.
      Object.defineProperty(this, '__measures', { value: m, configurable: true });
    }
    return this.__measures;
  }

  get reliability() {
    if (this.__reliability === undefined) {
      const r = summarizeReliability(this.records.rawRefs, this.measures);
      Object.defineProperty(this, '__reliability', { value: r, configurable: true });
    }
    return this.__reliability;
  }
}

function summarizeMeasures(records) {
  const count = records.length;
  const fieldValues = new Map();

  records.forEach((record) => {
    const data = record.data || {};
    Object.keys(data).forEach((field) => {
      if (!fieldValues.has(field)) fieldValues.set(field, []);
      fieldValues.get(field).push(data[field]);
    });
  });

  const fields = {};
  for (const [field, values] of fieldValues.entries()) {
    // Single pass: presence, numeric stats, and distinct numeric values. Uses a
    // running min/max loop (NOT Math.min(...spread), which overflows the call
    // stack on dense cells) and a numeric Set (not a stringified one).
    let present = 0;
    let numericCount = 0;
    let total = 0;
    let min = Infinity;
    let max = -Infinity;
    const numericDistinct = new Set();
    for (let i = 0; i < values.length; i += 1) {
      const value = values[i];
      if (value === null || value === undefined || value === '') continue;
      present += 1;
      const n = Number(value);
      if (Number.isFinite(n)) {
        numericCount += 1;
        total += n;
        if (n < min) min = n;
        if (n > max) max = n;
        numericDistinct.add(n);
      }
    }

    if (numericCount && numericCount / present >= 0.85) {
      const mean = total / numericCount;
      // Second pass for a numerically stable variance (sum of squared deviations
      // rather than E[x^2] - E[x]^2, which loses precision on large values).
      let variance = 0;
      for (let i = 0; i < values.length; i += 1) {
        const n = Number(values[i]);
        if (Number.isFinite(n)) {
          const d = n - mean;
          variance += d * d;
        }
      }
      variance /= numericCount;
      fields[field] = {
        type: 'number',
        count: numericCount,
        missing: count - numericCount,
        sum: total,
        mean,
        min,
        max,
        variance,
        stddev: Math.sqrt(variance),
        distinct: numericDistinct.size
      };
    } else {
      // Categorical: tally only when the field isn't numeric, so numeric fields
      // never pay for a category map.
      const counts = new Map();
      for (let i = 0; i < values.length; i += 1) {
        const value = values[i];
        if (value === null || value === undefined || value === '') continue;
        const key = String(value);
        counts.set(key, (counts.get(key) || 0) + 1);
      }
      const categories = Array.from(counts.entries())
        .map(([value, c]) => ({ value, count: c }))
        .sort((a, b) => b.count - a.count);
      fields[field] = {
        type: 'category',
        count: present,
        missing: count - present,
        distinct: categories.length,
        mode: categories[0]?.value ?? null,
        categories
      };
    }
  }

  return {
    count,
    weight: records.reduce((total, record) => total + (Number(record.weight) || 0), 0),
    fields
  };
}

function summarizeReliability(records, measures) {
  const count = records.length;
  const fields = Object.values(measures.fields || {});
  const missingFields = fields.filter((field) => field.missing > 0).length;
  const heterogeneousFields = fields.filter((field) => {
    if (field.type !== 'number' || !Number.isFinite(field.mean) || field.mean === 0) return false;
    return Math.abs(field.stddev / field.mean) > 1;
  }).length;

  const warnings = [];
  if (count > 0 && count < 5) warnings.push('low-sample-size');
  if (missingFields > 0) warnings.push('missing-values');
  if (heterogeneousFields > 0) warnings.push('high-within-cell-heterogeneity');

  return {
    sampleSize: count,
    sampleSizeClass: count < 5 ? 'low' : count < 20 ? 'medium' : 'high',
    missingFieldCount: missingFields,
    heterogeneousFieldCount: heterogeneousFields,
    warnings
  };
}

function comparabilityFor(aggregationMode, normalizationFunction) {
  const normalization = normalizationFunction || 'max-local';
  return {
    normalization,
    viewportDependent: aggregationMode === 'screen-grid' || aggregationMode === 'screen-hex',
    validAcrossZoom: false,
    comparableAcrossCells: normalization.includes('global') || normalization === 'z-score',
    comparableAcrossViewports: normalization.includes('global')
  };
}

function hasValue(value) {
  if (typeof value === 'number') return Number.isFinite(value) && value !== 0;
  if (value && typeof value === 'object') return Object.values(value).some((item) => {
    const numeric = Number(item);
    return Number.isFinite(numeric) && numeric !== 0;
  });
  return false;
}

/**
 * Aggregator.js
 * Pure business logic for aggregating points into grid cells
 */


class Aggregator {
  /**
   * Aggregate projected points into a grid
   * @param {Array} projectedPoints - Array of {x, y, w} projected points
   * @param {Array} originalData - Original data array for reference
   * @param {number} width - Canvas width in pixels
   * @param {number} height - Canvas height in pixels
   * @param {number} cellSizePixels - Size of each grid cell
   * @param {Function|string} aggregationFunction - Aggregation function or name (default: sum)
   * @param {Function} onAfterAggregate - Hook for post-aggregation calculations (optional)
   * @returns {Object} Aggregation result: {grid, cellData, cols, rows, width, height, cellSizePixels, customData}
   */
  static aggregate(projectedPoints, originalData, width, height, cellSizePixels, aggregationFunction = null, onAfterAggregate = null, semanticOptions = {}) {
    const cols = Math.ceil(width / cellSizePixels);
    const rows = Math.ceil(height / cellSizePixels);
    const grid = new Array(rows * cols).fill(0);
    const cellData = new Array(rows * cols).fill(null).map(() => []);
    const customData = new Array(rows * cols).fill(null);

    // Get aggregation function (default to sum for backward compatibility)
    const aggFn = aggregationFunction
      ? (AggregationFunctionRegistry.get(aggregationFunction) || aggregationFunction)
      : AggregationFunctions.sum;

    // First pass: collect all points into cellData
    for (let i = 0; i < projectedPoints.length; i++) {
      const p = projectedPoints[i];
      const col = Math.floor(p.x / cellSizePixels);
      const row = Math.floor(p.y / cellSizePixels);

      // Bounds check
      if (col >= 0 && col < cols && row >= 0 && row < rows) {
        const idx = row * cols + col;

        // Store original data point for glyph rendering and aggregation
        cellData[idx].push({
          data: originalData[i],
          weight: p.w,
          projectedX: p.x,
          projectedY: p.y,
        });
      }
    }

    // Second pass: apply aggregation function to each cell
    for (let idx = 0; idx < grid.length; idx++) {
      if (cellData[idx].length > 0) {
        grid[idx] = aggFn(cellData[idx]);
      }
    }

    // Third pass: Run post-aggregation hook if provided
    if (onAfterAggregate && typeof onAfterAggregate === 'function') {
      for (let idx = 0; idx < grid.length; idx++) {
        if (cellData[idx].length > 0) {
          // Pass (cellData, aggregatedValue, index, grid)
          // User can return custom data to be stored for this cell
          customData[idx] = onAfterAggregate(cellData[idx], grid[idx], idx, grid);
        }
      }
    }

    const result = {
      grid,
      cellData,
      customData,
      cols,
      rows,
      width,
      height,
      cellSizePixels,
    };

    // Semantic cells (`cells`/`populatedCells`/`cellSemantics`) are attached as
    // lazy getters: the render loop's default colour path never triggers them,
    // so aggregation stays cheap per frame. See SemanticCellSummarizer.attachLazy.
    return SemanticCellSummarizer.attachLazy(result, {
      aggregationMode: semanticOptions.aggregationMode || 'screen-grid',
      normalizationFunction: semanticOptions.normalizationFunction || 'max-local',
      zoomLevel: semanticOptions.zoomLevel ?? null
    });
  }

  /**
   * Instance method for convenience
   */
  constructor() {}

  /**
   * Aggregate using instance method
   * @param {Array} projectedPoints - Projected points
   * @param {Array} originalData - Original data
   * @param {number} width - Canvas width
   * @param {number} height - Canvas height
   * @param {number} cellSizePixels - Cell size
   * @param {Function|string} aggregationFunction - Aggregation function or name
   * @param {Function} onAfterAggregate - Post-aggregation hook
   * @returns {Object} Aggregation result
   */
  aggregate(projectedPoints, originalData, width, height, cellSizePixels, aggregationFunction = null, onAfterAggregate = null, semanticOptions = {}) {
    return Aggregator.aggregate(projectedPoints, originalData, width, height, cellSizePixels, aggregationFunction, onAfterAggregate, semanticOptions);
  }

  /**
   * Get statistics about a grid.
   * Cells count as "with data" when they contain points (when cellData is
   * available), so zero/negative aggregates are included in the stats.
   * @param {Object} aggregationResult - Result from aggregate()
   * @returns {Object} Statistics: {totalCells, cellsWithData, maxValue, minValue, avgValue, totalValue}
   */
  static getStats(aggregationResult) {
    const { grid, cellData } = aggregationResult;

    let count = 0;
    let maxValue = -Infinity;
    let minValue = Infinity;
    let sum = 0;
    let totalValue = 0;

    for (let i = 0; i < grid.length; i++) {
      const v = grid[i];
      if (typeof v === 'number') {
        totalValue += v;
      }
      const hasData = cellData
        ? Array.isArray(cellData[i]) && cellData[i].length > 0
        : v > 0;
      if (!hasData || typeof v !== 'number') continue;
      count++;
      if (v > maxValue) maxValue = v;
      if (v < minValue) minValue = v;
      sum += v;
    }

    return {
      totalCells: grid.length,
      cellsWithData: count,
      maxValue: count > 0 ? maxValue : 0,
      minValue: count > 0 ? minValue : 0,
      avgValue: count > 0 ? sum / count : 0,
      totalValue,
    };
  }

  getStats(aggregationResult) {
    return Aggregator.getStats(aggregationResult);
  }
}

/**
 * CellQueryEngine.js
 * Query engine for finding and accessing grid cells
 */

class CellQueryEngine {
  /**
   * Get cell information at a specific point
   * @param {Object} aggregationResult - Result from Aggregator.aggregate()
   * @param {Object} point - {x, y} coordinates
   * @returns {Object|null} Cell info: {col, row, value, cellData, x, y} or null
   */
  static getCellAt(aggregationResult, point) {
    if (!aggregationResult) return null;

    const { grid, cellData, cols, rows, cellSizePixels } = aggregationResult;
    const col = Math.floor(point.x / cellSizePixels);
    const row = Math.floor(point.y / cellSizePixels);

    // Bounds check
    if (col < 0 || col >= cols || row < 0 || row >= rows) {
      return null;
    }

    const idx = row * cols + col;
    // Use the per-cell lazy accessor (not `cells`, which would build a
    // SemanticCell for every populated cell in the grid just to answer a
    // single-point query — expensive on every hover/click).
    const semanticCell = aggregationResult.cellAt ? aggregationResult.cellAt(idx) : null;
    return decorateCell(semanticCell, {
      col,
      row,
      value: grid[idx],
      cellData: cellData[idx],
      x: col * cellSizePixels,
      y: row * cellSizePixels,
      cellSize: cellSizePixels,
      index: idx,
    });
  }

  /**
   * Get all cells with data in a rectangular region
   * @param {Object} aggregationResult - Aggregation result
   * @param {Object} bounds - {minX, minY, maxX, maxY}
   * @returns {Array} Array of cell info objects
   */
  static getCellsInBounds(aggregationResult, bounds) {
    if (!aggregationResult) return [];

    const { grid, cellData, cols, rows, cellSizePixels } = aggregationResult;
    const minCol = Math.floor(bounds.minX / cellSizePixels);
    const minRow = Math.floor(bounds.minY / cellSizePixels);
    const maxCol = Math.floor(bounds.maxX / cellSizePixels);
    const maxRow = Math.floor(bounds.maxY / cellSizePixels);

    const cells = [];

    for (let row = Math.max(0, minRow); row <= Math.min(rows - 1, maxRow); row++) {
      for (let col = Math.max(0, minCol); col <= Math.min(cols - 1, maxCol); col++) {
        const idx = row * cols + col;
        // "Has data" is based on point count so zero/negative aggregates
        // (e.g. from mean/min aggregation) are not silently dropped
        const hasData = cellData
          ? Array.isArray(cellData[idx]) && cellData[idx].length > 0
          : grid[idx] > 0;
        if (hasData) {
          const semanticCell = aggregationResult.cellAt ? aggregationResult.cellAt(idx) : null;
          cells.push(decorateCell(semanticCell, {
            col,
            row,
            value: grid[idx],
            cellData: cellData[idx],
            x: col * cellSizePixels,
            y: row * cellSizePixels,
            cellSize: cellSizePixels,
            index: idx,
          }));
        }
      }
    }

    return cells;
  }

  /**
   * Get all cells with data values above a threshold
   * @param {Object} aggregationResult - Aggregation result
   * @param {number} threshold - Minimum value
   * @returns {Array} Array of cell info objects
   */
  static getCellsAboveThreshold(aggregationResult, threshold) {
    if (!aggregationResult) return [];

    const { grid, cellData, cols, rows, cellSizePixels } = aggregationResult;
    const cells = [];

    for (let row = 0; row < rows; row++) {
      for (let col = 0; col < cols; col++) {
        const idx = row * cols + col;
        if (grid[idx] >= threshold) {
          const semanticCell = aggregationResult.cellAt ? aggregationResult.cellAt(idx) : null;
          cells.push(decorateCell(semanticCell, {
            col,
            row,
            value: grid[idx],
            cellData: cellData[idx],
            x: col * cellSizePixels,
            y: row * cellSizePixels,
            cellSize: cellSizePixels,
            index: idx,
          }));
        }
      }
    }

    return cells;
  }

  /**
   * Instance method for convenience
   */
  constructor(aggregationResult = null) {
    this.aggregationResult = aggregationResult;
  }

  /**
   * Set the aggregation result
   * @param {Object} aggregationResult - Result from aggregation
   */
  setAggregationResult(aggregationResult) {
    this.aggregationResult = aggregationResult;
  }

  /**
   * Query cell at point using stored result
   * @param {Object} point - {x, y}
   * @returns {Object|null} Cell info
   */
  getCellAt(point) {
    return CellQueryEngine.getCellAt(this.aggregationResult, point);
  }

  /**
   * Query cells in bounds
   * @param {Object} bounds - Bounding rectangle
   * @returns {Array} Cells in bounds
   */
  getCellsInBounds(bounds) {
    return CellQueryEngine.getCellsInBounds(this.aggregationResult, bounds);
  }

  /**
   * Query cells above threshold
   * @param {number} threshold - Threshold value
   * @returns {Array} Cells above threshold
   */
  getCellsAboveThreshold(threshold) {
    return CellQueryEngine.getCellsAboveThreshold(this.aggregationResult, threshold);
  }
}

/**
 * Merge query-specific fields onto a semantic cell WITHOUT spreading it: the
 * cell's `measures`/`reliability` are prototype getters, so a spread would drop
 * them. Inheriting via `Object.create` keeps them lazily accessible. When there
 * is no semantic cell (empty cell / semantics disabled), falls back to a plain
 * object carrying just the query fields.
 */
function decorateCell(cell, extras) {
  return Object.assign(Object.create(cell || null), extras);
}

/**
 * CanvasManager.js
 * Manages canvas creation, sizing, and cleanup
 */

class CanvasManager {
  constructor() {
    this.overlayCanvas = null;
    this.ctx = null;
    this.resizeObserver = null;
    this.map = null;
  }

  /**
   * Initialize the canvas overlay
   * @param {Object} map - MapLibre GL map instance
   * @throws {Error} If canvas cannot be initialized
   */
  init(map) {
    this.map = map;

    const canvas = map.getCanvas();
    if (!canvas) {
      throw new Error('Canvas not available from map');
    }

    // Create a 2D canvas overlay for grid rendering
    const overlayCanvas = document.createElement('canvas');
    overlayCanvas.style.position = 'absolute';
    overlayCanvas.style.top = '0';
    overlayCanvas.style.left = '0';
    overlayCanvas.style.pointerEvents = 'none';
    overlayCanvas.style.zIndex = '1'; // Ensure visibility

    // Insert the overlay canvas into the map container
    const container = map.getContainer();
    container.appendChild(overlayCanvas);

    this.overlayCanvas = overlayCanvas;
    const ctx = overlayCanvas.getContext('2d');
    if (!ctx) {
      throw new Error('Could not get 2D context from overlay canvas');
    }
    this.ctx = ctx;

    // Debug: initialization
    try {
      // eslint-disable-next-line import/no-dynamic-require, global-require
      const { Logger } = require('../utils/Logger.js');
      if (Logger) Logger.log('CanvasManager initialized', {
        canvasSize: { width: canvas.width, height: canvas.height },
        devicePixelRatio: window.devicePixelRatio,
      });
    } catch (e) {
      // ignore
    }

    // Initial size and DPI setup
    this.resize();
    this._setupResizeObserver();
  }

  /**
   * Get the 2D rendering context
   * @returns {CanvasRenderingContext2D} 2D context
   */
  getContext() {
    return this.ctx;
  }

  /**
   * Get the overlay canvas element
   * @returns {HTMLCanvasElement} Canvas element
   */
  getCanvas() {
    return this.overlayCanvas;
  }

  /**
   * Resize canvas to match map canvas with DPI scaling
   */
  resize() {
    if (!this.map || !this.overlayCanvas) return;

    const canvas = this.map.getCanvas();
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;

    // Update overlay canvas size with DPI scaling
    this.overlayCanvas.width = rect.width * dpr;
    this.overlayCanvas.height = rect.height * dpr;
    this.overlayCanvas.style.width = rect.width + 'px';
    this.overlayCanvas.style.height = rect.height + 'px';

    // Set transform for DPI scaling
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    try {
      // eslint-disable-next-line import/no-dynamic-require, global-require
      const { Logger } = require('../utils/Logger.js');
      if (Logger) Logger.log('Canvas resized:', {
        displaySize: { width: rect.width, height: rect.height },
        deviceSize: { width: this.overlayCanvas.width, height: this.overlayCanvas.height },
        dpr,
      });
    } catch (e) {
      // ignore
    }
  }

  /**
   * Clear the canvas
   */
  clear() {
    if (!this.ctx || !this.overlayCanvas) return;

    // Use display size (same as renderer) since transform is already applied
    const { width, height } = this.getDisplaySize();
    this.ctx.clearRect(0, 0, width, height);
  }

  /**
   * Get canvas dimensions in CSS pixels
   * @returns {Object} {width, height}
   */
  getDisplaySize() {
    if (!this.overlayCanvas) return { width: 0, height: 0 };

    return {
      width: this.overlayCanvas.width / (window.devicePixelRatio || 1),
      height: this.overlayCanvas.height / (window.devicePixelRatio || 1),
    };
  }

  /**
   * Setup ResizeObserver to handle window/container resizes
   * @private
   */
  _setupResizeObserver() {
    const resizeObserver = new ResizeObserver(() => {
      this.resize();
    });

    resizeObserver.observe(this.map.getCanvas());
    this.resizeObserver = resizeObserver;
  }

  /**
   * Clean up resources
   */
  cleanup() {
    // Unbind resize observer
    if (this.resizeObserver) {
      this.resizeObserver.disconnect();
      this.resizeObserver = null;
    }

    // Remove canvas from DOM
    if (this.overlayCanvas && this.overlayCanvas.parentNode) {
      this.overlayCanvas.parentNode.removeChild(this.overlayCanvas);
    }

    this.overlayCanvas = null;
    this.ctx = null;
    this.map = null;

    try {
      // eslint-disable-next-line import/no-dynamic-require, global-require
      const { Logger } = require('../utils/Logger.js');
      if (Logger) Logger.log('CanvasManager cleaned up');
    } catch (e) {
      // ignore
    }
  }
}

/**
 * NormalizationFunctionRegistry.js
 * Registry for normalization functions (max-local, max-global, z-score, percentile, etc.)
 * Allows users to provide custom normalization functions or use built-in ones
 */

const _registry$2 = new Map();

const NormalizationFunctionRegistry = {
  /**
   * Register a normalization function
   * @param {string} name - Function name
   * @param {Function} fn - Normalization function: (grid, cellValue, cellIndex, context) => number
   * @param {Object} options - { overwrite: false }
   */
  register(name, fn, { overwrite = false } = {}) {
    if (!name || typeof name !== 'string') {
      throw new Error('NormalizationFunctionRegistry.register: name must be a non-empty string');
    }
    if (!fn || typeof fn !== 'function') {
      throw new Error('NormalizationFunctionRegistry.register: fn must be a function');
    }
    if (_registry$2.has(name) && !overwrite) {
      throw new Error(`NormalizationFunctionRegistry: function "${name}" already exists`);
    }
    _registry$2.set(name, fn);
  },

  /**
   * Get a normalization function by name
   * @param {string} name - Function name
   * @returns {Function|null} Normalization function or null if not found
   */
  get(name) {
    if (typeof name === 'function') {
      // Allow direct function passing
      return name;
    }
    return _registry$2.get(name) || null;
  },

  /**
   * Check if a function exists
   * @param {string} name - Function name
   * @returns {boolean}
   */
  has(name) {
    return _registry$2.has(name);
  },

  /**
   * List all registered function names
   * @returns {Array<string>}
   */
  list() {
    return Array.from(_registry$2.keys());
  },

  /**
   * Unregister a function
   * @param {string} name - Function name
   * @returns {boolean} True if removed
   */
  unregister(name) {
    return _registry$2.delete(name);
  },

  /**
   * Clear all registered functions
   */
  clear() {
    _registry$2.clear();
  },
};

/**
 * MaxLocalNormalization.js
 * Max-local normalization (default)
 * Normalizes values relative to the maximum value in the current grid
 */

/**
 * Max-local normalization function
 * @param {Array<number>} grid - Array of cell values
 * @param {number} cellValue - Value of the current cell
 * @param {number} cellIndex - Index of the current cell
 * @param {Object} context - Context object with stats: {max, min, mean, std, totalValue, cellsWithData}
 * @returns {number} Normalized value (0-1)
 */
function maxLocalNormalization(grid, cellValue, cellIndex, context) {
  if (!Number.isFinite(cellValue)) {
    return 0;
  }
  if (context.min < 0) {
    const range = context.max - context.min;
    if (range === 0) return cellValue === 0 ? 0 : 1;
    return (cellValue - context.min) / range;
  }
  if (cellValue === 0 || context.max === 0) {
    return 0;
  }
  return cellValue / context.max;
}

/**
 * MaxGlobalNormalization.js
 * Max-global normalization
 * Normalizes values relative to a global maximum (must be provided in context)
 */

/**
 * Max-global normalization function
 * @param {Array<number>} grid - Array of cell values
 * @param {number} cellValue - Value of the current cell
 * @param {number} cellIndex - Index of the current cell
 * @param {Object} context - Context object with stats: {max, min, mean, std, totalValue, cellsWithData, globalMax}
 * @returns {number} Normalized value (0-1)
 */
function maxGlobalNormalization(grid, cellValue, cellIndex, context) {
  const globalMax = context.globalMax || context.max;
  const globalMin = context.globalMin ?? context.min;
  if (!Number.isFinite(cellValue)) {
    return 0;
  }
  if (globalMin < 0) {
    const range = globalMax - globalMin;
    if (range === 0) return cellValue === 0 ? 0 : 1;
    return (cellValue - globalMin) / range;
  }
  if (cellValue === 0 || globalMax === 0) {
    return 0;
  }
  return cellValue / globalMax;
}

/**
 * ZScoreNormalization.js
 * Z-score normalization
 * Normalizes values using z-score: (value - mean) / std
 * Result is then mapped to 0-1 range using min-max scaling
 */

/**
 * Z-score normalization function
 * @param {Array<number>} grid - Array of cell values
 * @param {number} cellValue - Value of the current cell
 * @param {number} cellIndex - Index of the current cell
 * @param {Object} context - Context object with stats: {max, min, mean, std, totalValue, cellsWithData}
 * @returns {number} Normalized value (0-1)
 */
function zScoreNormalization(grid, cellValue, cellIndex, context) {
  if (!Number.isFinite(cellValue) || context.std === 0) {
    return 0;
  }
  if (cellValue === 0 && !Array.isArray(context.values)) {
    return 0;
  }

  // z-score is a monotonic linear transform, so the min/max z-scores are the
  // transforms of the min/max values already provided in the context stats.
  const zScore = (cellValue - context.mean) / context.std;
  const minZ = (context.min - context.mean) / context.std;
  const maxZ = (context.max - context.mean) / context.std;

  // Map z-score to 0-1 range
  if (maxZ === minZ) {
    return 0.5; // All values are the same
  }

  // The renderer clamps normalized output to [0, 1] centrally, so no clamp here.
  return (zScore - minZ) / (maxZ - minZ);
}

/**
 * PercentileNormalization.js
 * Percentile normalization
 * Normalizes values based on their percentile rank in the distribution
 */

/**
 * Percentile normalization function
 * @param {Array<number>} grid - Array of cell values
 * @param {number} cellValue - Value of the current cell
 * @param {number} cellIndex - Index of the current cell
 * @param {Object} context - Context object with stats: {max, min, mean, std, totalValue, cellsWithData, sortedValues}
 *   `sortedValues` (ascending array of cell values with data) enables an O(log n)
 *   binary-search rank; the renderer provides it automatically.
 * @returns {number} Normalized value (0-1) representing percentile rank
 */
function percentileNormalization(grid, cellValue, cellIndex, context) {
  if (!Number.isFinite(cellValue)) {
    return 0;
  }
  if (cellValue === 0 && !Array.isArray(context.values)) {
    return 0;
  }

  // Fast path: binary search over pre-sorted values from the render context
  const sorted = context && context.sortedValues;
  if (sorted && sorted.length > 0) {
    let lo = 0;
    let hi = sorted.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (sorted[mid] <= cellValue) {
        lo = mid + 1;
      } else {
        hi = mid;
      }
    }
    return lo / sorted.length;
  }

  // Fallback for direct callers without a prepared sortedValues context.
  // Prefer the semantic `context.values` set when present; otherwise derive it,
  // counting non-zero cells (including negatives) so signed aggregates rank.
  const cellsWithData = Array.isArray(context.values)
    ? context.values
    : grid.filter(v => Number.isFinite(v) && v !== 0);
  if (cellsWithData.length === 0) {
    return 0;
  }

  // Count how many values are less than or equal to current value
  const rank = cellsWithData.filter(v => v <= cellValue).length;

  // Return percentile rank (0-1)
  return rank / cellsWithData.length;
}

/**
 * Normalization Functions Index
 * Registers all built-in normalization functions
 */


// Export convenience object with all built-in functions
const NormalizationFunctions = {
  maxLocal: maxLocalNormalization,
  maxGlobal: maxGlobalNormalization,
  zScore: zScoreNormalization,
  percentile: percentileNormalization,
};

// Register built-in functions
function _registerBuiltins$2() {
  NormalizationFunctionRegistry.register('max-local', maxLocalNormalization);
  NormalizationFunctionRegistry.register('max-global', maxGlobalNormalization);
  NormalizationFunctionRegistry.register('z-score', zScoreNormalization);
  NormalizationFunctionRegistry.register('percentile', percentileNormalization);
}

_registerBuiltins$2();

/**
 * Renderer.js
 * Canvas drawing logic for grid cells
 */


// Built-in normalizations that never read `context.sortedValues`. When the
// active normalization is one of these, the renderer skips the per-frame
// O(n log n) sort entirely (the common max-local/max-global/z-score paths).
// Percentile — and any custom function that might read sortedValues — is not
// listed, so it still gets a prepared sorted array (percentile also has its own
// fallback in PercentileNormalization.js if the array is ever absent).
const NON_SORTING_NORMALIZATIONS = new Set([
  maxLocalNormalization,
  maxGlobalNormalization,
  zScoreNormalization,
]);

class Renderer {
  constructor() {}

  /**
   * Check whether a grid cell contains data.
   * Prefers the per-cell point list (a cell that aggregates to 0 or a negative
   * value still contains data); falls back to inspecting the value itself.
   * @private
   */
  static _cellHasData(value, points) {
    if (points !== undefined && points !== null) {
      return Array.isArray(points) && points.length > 0;
    }
    if (typeof value === 'number') {
      return value > 0;
    }
    // For objects (multi-attribute aggregation), check if any numeric property > 0
    return !!value && typeof value === 'object' &&
      Object.values(value).some(v => typeof v === 'number' && v > 0);
  }

  /**
   * Extract a single numeric value from a cell value that may be a number or
   * an object (multi-attribute aggregation).
   * @private
   */
  static _numericCellValue(value) {
    if (typeof value === 'number') {
      return value;
    }
    if (value && typeof value === 'object') {
      let sum = 0;
      let found = false;
      for (const v of Object.values(value)) {
        if (typeof v === 'number') {
          sum += v;
          found = true;
        }
      }
      return found ? sum : 0;
    }
    return 0;
  }

  /**
   * Compute statistics for normalization context
   * @param {Array} grid - Array of aggregated cell values
   * @param {Array<Array>|null} cellData - Optional per-cell point lists; when
   *   provided, cells are counted as "with data" based on point count rather
   *   than value > 0 (so zero/negative aggregates are not dropped).
   * @param {Object} [options]
   * @param {boolean} [options.needsSorted=true] - When false, `sortedValues` is
   *   left empty so the render loop avoids an O(n log n) sort every frame. Only
   *   the percentile normalization consumes `sortedValues`; the default paths do
   *   not, so callers that know the active normalization can opt out.
   * @private
   */
  static _computeStats(grid, cellData = null, { needsSorted = true } = {}) {
    const values = [];
    for (let i = 0; i < grid.length; i++) {
      const points = cellData ? cellData[i] : undefined;
      if (Renderer._cellHasData(grid[i], points)) {
        values.push(Renderer._numericCellValue(grid[i]));
      }
    }

    if (values.length === 0) {
      return {
        max: 0,
        min: 0,
        mean: 0,
        std: 0,
        totalValue: 0,
        cellsWithData: 0,
        sortedValues: [],
      };
    }

    // Single pass for min/max/sum (avoids Math.max(...values) stack overflow
    // on large grids), second pass for variance.
    let min = Infinity;
    let max = -Infinity;
    let totalValue = 0;
    for (const v of values) {
      if (v < min) min = v;
      if (v > max) max = v;
      totalValue += v;
    }
    const mean = totalValue / values.length;
    let variance = 0;
    for (const v of values) {
      variance += (v - mean) * (v - mean);
    }
    variance /= values.length;
    const std = Math.sqrt(variance);

    const sortedValues = needsSorted ? values.slice().sort((a, b) => a - b) : [];

    return {
      max,
      min,
      mean,
      std,
      totalValue,
      cellsWithData: values.length,
      sortedValues,
    };
  }

  /**
   * Public stats helper for aggregation modes that need renderer-compatible
   * normalization context.
   */
  static computeStats(grid, cellData = null, options = {}) {
    return Renderer._computeStats(grid, cellData, options);
  }

  /**
   * Whether a resolved normalization function reads `context.sortedValues`.
   * Used to decide if `_computeStats` should pay for the per-frame sort.
   */
  static _needsSortedValues(normFn) {
    return !NON_SORTING_NORMALIZATIONS.has(normFn);
  }

  /**
   * Render grid cells to canvas
   * @param {Object} aggregationResult - Result from Aggregator.aggregate()
   * @param {CanvasRenderingContext2D} ctx - Canvas 2D context
   * @param {Object} config - Configuration options
   * @param {Function} config.colorScale - Color function: (normalizedValue) => [r, g, b, a]
   * @param {boolean} config.enableGlyphs - Enable glyph rendering
   * @param {Function} config.onDrawCell - Custom glyph drawing callback
   * @param {number} config.glyphSize - Glyph size factor
   * @param {Function|string} config.normalizationFunction - Normalization function or name (default: max-local)
   * @param {Object} config.normalizationContext - Additional context for normalization (e.g., globalMax)
   */
  static render(aggregationResult, ctx, config) {
    if (!aggregationResult || !ctx) {
      Logger.log('[Renderer] No aggregation result or context available for rendering', {
        hasResult: !!aggregationResult,
        hasContext: !!ctx
      });
      return;
    }

    // NB: `cells` (semantic summaries) is intentionally NOT destructured here.
    // It is a lazy getter on the result; reading it eagerly would build every
    // semantic cell each frame. It is accessed only inside the glyph branch below.
    const { grid, cellData, customData = [], cols, rows, cellSizePixels } = aggregationResult;
    const { 
      colorScale, 
      enableGlyphs, 
      onDrawCell, 
      glyphSize, 
      showBackground,
      normalizationFunction,
      normalizationContext = {},
      zoomLevel = 0, // Passed from Layer
      isHovered = false, // Current cell hovered state
      hoveredIndex = -1 // Global hovered index
    } = config;

    // Get normalization function (default to max-local for backward compatibility)
    const normFn = normalizationFunction
      ? (NormalizationFunctionRegistry.get(normalizationFunction) || normalizationFunction)
      : NormalizationFunctions.maxLocal;

    // Compute stats for normalization (cell "has data" is based on point
    // count, so cells that aggregate to 0 or negative values still render).
    // Only sort cell values when the active normalization actually needs them.
    const stats = Renderer._computeStats(grid, cellData, {
      needsSorted: Renderer._needsSortedValues(normFn),
    });

    if (stats.cellsWithData === 0) {
      return;
    }

    // Build normalization context
    const normContext = {
      ...stats,
      ...normalizationContext,
    };

    // Clear canvas
    ctx.clearRect(0, 0, aggregationResult.width, aggregationResult.height);

    // Render each cell
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const idx = r * cols + c;
        const val = grid[idx];

        if (Renderer._cellHasData(val, cellData ? cellData[idx] : undefined)) {
          const x = c * cellSizePixels;
          const y = r * cellSizePixels;

          // Normalize value using normalization function
          // For objects, pass the primary value or the first numeric value
          const cellValue = typeof val === 'number'
            ? val
            : (val && typeof val === 'object'
              ? (val.value !== undefined ? val.value : Object.values(val).find(v => typeof v === 'number') || 0)
              : 0);

          let normVal = normFn(grid, cellValue, idx, normContext);

          // Skip normalization if result is not a number (e.g., multi-attribute aggregation)
          if (typeof normVal !== 'number' || isNaN(normVal)) {
            continue;
          }

          // Clamp so colorScale/onDrawCell always receive a value in [0, 1]
          // (negative aggregates or globalMax overrides can fall outside)
          normVal = Math.min(1, Math.max(0, normVal));

          // Determine if background should be drawn
          // New default: when glyphs are active (enableGlyphs && onDrawCell),
          // backgrounds are OFF unless showBackground is explicitly true.
          // When glyphs are not active, backgrounds remain ON by default.
          const glyphsActive = enableGlyphs && !!onDrawCell;
          const shouldShowBackground = glyphsActive
            ? showBackground === true
            : showBackground !== false;
          const drawBackground = !glyphsActive || shouldShowBackground;

          // Draw background if needed
          if (drawBackground) {
            Renderer._drawCell(ctx, x, y, cellSizePixels, normVal, colorScale, enableGlyphs && onDrawCell);
          }

          // Draw glyph on top if enabled
          if (enableGlyphs && onDrawCell) {
            Renderer._drawGlyph(
              ctx,
              x,
              y,
              cellSizePixels,
              normVal,
              glyphSize,
              onDrawCell,
              cellData[idx],
              c,
              r,
              idx,
              customData[idx],
              // Lazy: cellAt() builds just this cell (or reuses the full array
              // if something else already forced it this frame); the expensive
              // measures/reliability on the cell remain lazy until the
              // callback actually reads them.
              aggregationResult.cellAt ? aggregationResult.cellAt(idx) : null,
              {
                value: val,
                normalizedValue: normVal,
                zoomLevel,
                isHovered: (idx === hoveredIndex),
                grid
              }
            );
          }
        }
      }
    }
  }

  /**
   * Draw a colored cell
   * @private
   */
  static _drawCell(ctx, x, y, size, normVal, colorScale, withGlyphs = false) {
    const [rC, gC, bC, aC] = colorScale(normVal);
    // Reduce opacity slightly when glyphs are enabled to make them stand out
    const opacity = withGlyphs ? aC * 0.6 : aC;
    ctx.fillStyle = `rgba(${rC}, ${gC}, ${bC}, ${opacity / 255})`;
    ctx.fillRect(x, y, size, size);
  }

  /**
   * Draw a custom glyph
   * @private
   */
  static _drawGlyph(
    ctx,
    x,
    y,
    cellSize,
    normVal,
    glyphSize,
    onDrawCell,
    cellDataArray,
    col,
    row,
    index,
    customData = null,
    semanticCell = null,
    context = {}
  ) {
    const cellCenterX = x + cellSize / 2;
    const cellCenterY = y + cellSize / 2;
    const glyphRadius = (cellSize * glyphSize) / 2;

    ctx.save();

    try {
      // The semantic cell already carries cellData/customData/col/row/index/
      // cellSize/value as own props. Populate the per-draw fields in place and
      // pass the cell directly — no per-glyph allocation. (Profiling showed a
      // wrapper object per glyph, via Object.create or spread, dominated the
      // glyph render path.) Lazy `measures`/`reliability` stay lazy on the cell.
      const cellArg = semanticCell
        ? semanticCell.withRenderState(context.normalizedValue, glyphRadius, context.isHovered, context.grid, context.zoomLevel)
        : { cellData: cellDataArray, col, row, index, glyphRadius, cellSize, customData, ...context };

      onDrawCell(ctx, cellCenterX, cellCenterY, normVal, cellArg);
    } catch (e) {
      Logger.error('Error in onDrawCell callback:', e);
    }

    ctx.restore();
  }

  /**
   * Instance method for convenience
   */
  render(aggregationResult, ctx, config) {
    Renderer.render(aggregationResult, ctx, config);
  }

  /**
   * Render with glyph mode enabled
   * @param {Object} aggregationResult - Aggregation result
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {Function} onDrawCell - Glyph drawing callback
   * @param {number} glyphSize - Glyph size (0-1)
   */
  renderGlyphs(aggregationResult, ctx, onDrawCell, glyphSize = 0.8) {
    Renderer.render(aggregationResult, ctx, {
      enableGlyphs: true,
      onDrawCell,
      glyphSize,
      colorScale: () => [0, 0, 0, 0], // Not used in glyph mode
    });
  }

  /**
   * Render with color mode enabled
   * @param {Object} aggregationResult - Aggregation result
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {Function} colorScale - Color scale function
   */
  renderColors(aggregationResult, ctx, colorScale) {
    Renderer.render(aggregationResult, ctx, {
      enableGlyphs: false,
      colorScale,
    });
  }
}

/**
 * EventBinder.js
 * Manages event binding and unbinding
 */

class EventBinder {
  constructor() {
    this.map = null;
    this.handlers = {};
  }

  /**
   * Bind events to the map
   * @param {Object} map - MapLibre map instance
   * @param {Object} eventHandlers - Object with handler methods
   * @param {Function} eventHandlers.handleHover - Hover handler
   * @param {Function} eventHandlers.handleClick - Click handler
   * @param {Function} eventHandlers.handleZoom - Zoom handler
   * @param {Function} eventHandlers.handleMove - Move handler
   */
  bind(map, eventHandlers) {
    this.map = map;

    // Create bound handlers that preserve context
    this.handlers.onMouseMove = (e) => eventHandlers.handleHover(e);
    this.handlers.onClick = (e) => eventHandlers.handleClick(e);
    this.handlers.onZoom = () => eventHandlers.handleZoom();
    this.handlers.onMove = () => eventHandlers.handleMove();

    // Attach to map
    this.map.on('mousemove', this.handlers.onMouseMove);
    this.map.on('click', this.handlers.onClick);
    this.map.on('zoom', this.handlers.onZoom);
    this.map.on('move', this.handlers.onMove);

    // Debug-only message
    // Importing Logger here would create a module-level dependency; prefer silent default.
    try {
      // eslint-disable-next-line import/no-dynamic-require, global-require
      const { Logger } = require('../utils/Logger.js');
      if (Logger) Logger.log('Events bound to map');
    } catch (e) {
      // ignore
    }
  }

  /**
   * Unbind events from the map
   */
  unbind() {
    if (!this.map) return;

    this.map.off('mousemove', this.handlers.onMouseMove);
    this.map.off('click', this.handlers.onClick);
    this.map.off('zoom', this.handlers.onZoom);
    this.map.off('move', this.handlers.onMove);

    this.handlers = {};
    this.map = null;

    try {
      // eslint-disable-next-line import/no-dynamic-require, global-require
      const { Logger } = require('../utils/Logger.js');
      if (Logger) Logger.log('Events unbound from map');
    } catch (e) {
      // ignore
    }
  }

  /**
   * Bind a specific event
   * @param {string} eventName - Event name (e.g., 'mousemove', 'click')
   * @param {Function} handler - Handler function
   */
  bindEvent(eventName, handler) {
    if (!this.map) return;

    const boundHandler = (e) => handler(e);
    this.handlers[eventName] = boundHandler;
    this.map.on(eventName, boundHandler);
  }

  /**
   * Unbind a specific event
   * @param {string} eventName - Event name
   */
  unbindEvent(eventName) {
    if (!this.map || !this.handlers[eventName]) return;

    this.map.off(eventName, this.handlers[eventName]);
    delete this.handlers[eventName];
  }
}

/**
 * EventHandlers.js
 * Event handler implementations
 */


class EventHandlers {
  /**
   * Handle hover events
   * @param {Object} event - MapLibre mouse event
   * @param {Object} queryTarget - CellQueryEngine instance or ScreenGridLayerGL layer
   * @param {Function} onHover - Hover callback from config
   */
  static handleHover(event, queryTarget, onHover) {
    if (!onHover || !queryTarget) return;

    // Support both CellQueryEngine and ScreenGridLayerGL layer
    // Both have getCellAt method, so call it directly
    const cell = queryTarget.getCellAt({ x: event.point.x, y: event.point.y });
    if (cell) {
      onHover({ cell, event });
    }
  }

  /**
   * Handle click events
   * @param {Object} event - MapLibre click event
   * @param {Object} queryTarget - CellQueryEngine instance or ScreenGridLayerGL layer
   * @param {Function} onClick - Click callback from config
   */
  static handleClick(event, queryTarget, onClick) {
    if (!onClick || !queryTarget) return;

    // Support both CellQueryEngine and ScreenGridLayerGL layer
    // Both have getCellAt method, so call it directly
    const cell = queryTarget.getCellAt({ x: event.point.x, y: event.point.y });
    onClick({ cell, event });
  }

  /**
   * Handle zoom events
   * @param {Object} map - MapLibre map instance
   * @param {Object} config - Layer configuration
   * @param {Function} onZoom - Callback after zoom handling
   */
  static handleZoom(map, config, onZoom) {
    if (config.zoomBasedSize) {
      EventHandlers._updateCellSizeBasedOnZoom(map, config);
    }
    if (onZoom) onZoom();
  }

  /**
   * Handle move events
   * @param {Function} onMove - Callback when map moves
   */
  static handleMove(onMove) {
    if (onMove) onMove();
  }

  /**
   * Update cell size based on zoom level
   * @private
   */
  static _updateCellSizeBasedOnZoom(map, config) {
    if (!map) return;

    const zoom = map.getZoom();
    const baseZoom = 11;
    const zoomFactor = Math.pow(2, zoom - baseZoom);
    const newCellSize = Math.max(
      config.minCellSize,
      Math.min(config.maxCellSize, config.cellSizePixels / zoomFactor)
    );

    if (Math.abs(newCellSize - config.cellSizePixels) > 1) {
      config.cellSizePixels = newCellSize;
      Logger.log('Cell size updated based on zoom:', {
        zoom,
        zoomFactor,
        newCellSize,
      });
    }
  }

  /**
   * Instance methods for convenience
   */
  handleHover(event, cellQueryEngine, onHover) {
    EventHandlers.handleHover(event, cellQueryEngine, onHover);
  }

  handleClick(event, cellQueryEngine, onClick) {
    EventHandlers.handleClick(event, cellQueryEngine, onClick);
  }

  handleZoom(map, config, onZoom) {
    EventHandlers.handleZoom(map, config, onZoom);
  }

  handleMove(onMove) {
    EventHandlers.handleMove(onMove);
  }
}

/**
 * GlyphUtilities.js
 * Static utility methods for drawing different glyph types
 */

class GlyphUtilities {
  /**
   * Draw a simple circle glyph
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {number} radius - Circle radius
   * @param {string} color - Fill color (default: '#ff0000')
   * @param {number} alpha - Opacity 0-1 (default: 0.8)
   */
  static drawCircleGlyph(ctx, x, y, radius, color = '#ff0000', alpha = 0.8) {
    ctx.globalAlpha = alpha;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.fill();
  }

  /**
   * Draw a bar chart glyph showing multiple values
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} values - Array of numeric values
   * @param {number} maxValue - Maximum value for scale
   * @param {number} cellSize - Cell size in pixels
   * @param {Array} colors - Array of colors for bars (default: ['#ff6b6b', '#4ecdc4', '#45b7d1'])
   */
  static drawBarGlyph(
    ctx,
    x,
    y,
    values,
    maxValue,
    cellSize,
    colors = ['#ff6b6b', '#4ecdc4', '#45b7d1']
  ) {
    const barWidth = cellSize / values.length;
    const maxHeight = cellSize * 0.8;

    values.forEach((value, i) => {
      const barHeight = (value / maxValue) * maxHeight;
      const barX = x - cellSize / 2 + i * barWidth;
      const barY = y + maxHeight / 2 - barHeight;

      ctx.fillStyle = colors[i % colors.length];
      ctx.fillRect(barX, barY, barWidth * 0.8, barHeight);
    });
  }

  /**
   * Draw a pie chart glyph
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} values - Array of numeric values for slices
   * @param {number} radius - Pie radius
   * @param {Array} colors - Array of colors for slices (default: ['#ff6b6b', '#4ecdc4', '#45b7d1'])
   */
  static drawPieGlyph(
    ctx,
    x,
    y,
    values,
    radius,
    colors = ['#ff6b6b', '#4ecdc4', '#45b7d1']
  ) {
    const total = values.reduce((sum, val) => sum + val, 0);
    if (total === 0) return;

    let currentAngle = 0;
    values.forEach((value, i) => {
      const sliceAngle = (value / total) * 2 * Math.PI;
      ctx.fillStyle = colors[i % colors.length];
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.arc(x, y, radius, currentAngle, currentAngle + sliceAngle);
      ctx.closePath();
      ctx.fill();
      currentAngle += sliceAngle;
    });
  }

  /**
   * Draw a scatter plot glyph showing individual data points
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} points - Array of point objects with weight property
   * @param {number} cellSize - Cell size in pixels
   * @param {string} color - Point color (default: '#ff0000')
   */
  static drawScatterGlyph(ctx, x, y, points, cellSize, color = '#ff0000') {
    const maxRadius = cellSize * 0.3;
    const minRadius = 2;

    points.forEach((point) => {
      const normalizedWeight = Math.max(0.1, point.weight);
      const radius = minRadius + normalizedWeight * (maxRadius - minRadius);
      const alpha = Math.min(0.8, normalizedWeight);

      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, 2 * Math.PI);
      ctx.fill();
    });
  }

  /**
   * Draw a donut chart glyph (pie chart with hole)
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} values - Array of numeric values
   * @param {number} outerRadius - Outer radius
   * @param {number} innerRadius - Inner radius (hole size)
   * @param {Array} colors - Array of colors (default: ['#ff6b6b', '#4ecdc4', '#45b7d1'])
   */
  static drawDonutGlyph(
    ctx,
    x,
    y,
    values,
    outerRadius,
    innerRadius,
    colors = ['#ff6b6b', '#4ecdc4', '#45b7d1']
  ) {
    const total = values.reduce((sum, val) => sum + val, 0);
    if (total === 0) return;

    let currentAngle = 0;
    values.forEach((value, i) => {
      const sliceAngle = (value / total) * 2 * Math.PI;
      ctx.fillStyle = colors[i % colors.length];
      ctx.beginPath();
      ctx.arc(x, y, outerRadius, currentAngle, currentAngle + sliceAngle);
      ctx.arc(x, y, innerRadius, currentAngle + sliceAngle, currentAngle, true);
      ctx.closePath();
      ctx.fill();
      currentAngle += sliceAngle;
    });
  }

  /**
   * Draw a heatmap-style glyph (color intensity)
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {number} radius - Circle radius
   * @param {number} normalizedValue - Value from 0-1
   * @param {Function} colorScale - Function: (value) => colorString
   */
  static drawHeatmapGlyph(ctx, x, y, radius, normalizedValue, colorScale) {
    ctx.fillStyle = colorScale(normalizedValue);
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.fill();
  }

  /**
   * Draw a radial bar glyph (bars radiating from center)
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} values - Array of values
   * @param {number} maxValue - Max value for scaling
   * @param {number} maxRadius - Maximum bar length
   * @param {string} color - Bar color
   */
  static drawRadialBarGlyph(ctx, x, y, values, maxValue, maxRadius, color = '#ff0000') {
    const barCount = values.length;
    const angleStep = (2 * Math.PI) / barCount;

    values.forEach((value, i) => {
      const angle = i * angleStep;
      const barLength = (value / maxValue) * maxRadius;

      const x1 = x + Math.cos(angle) * (maxRadius - barLength);
      const y1 = y + Math.sin(angle) * (maxRadius - barLength);
      const x2 = x + Math.cos(angle) * maxRadius;
      const y2 = y + Math.sin(angle) * maxRadius;

      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    });
  }

  /**
   * Draw a time series line chart glyph
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} x - Center X coordinate
   * @param {number} y - Center Y coordinate
   * @param {Array} timeSeriesData - Array of {year, value} objects, sorted by year
   * @param {number} cellSize - Cell size in pixels
   * @param {Object} options - Optional configuration
   * @param {string} options.lineColor - Line color (default: '#3498db')
   * @param {string} options.pointColor - Point color (default: '#e74c3c')
   * @param {number} options.lineWidth - Line width (default: 2)
   * @param {number} options.pointRadius - Point radius (default: 2)
   * @param {boolean} options.showPoints - Whether to show data points (default: true)
   * @param {boolean} options.showArea - Whether to fill area under line (default: false)
   * @param {string} options.areaColor - Area fill color (default: 'rgba(52, 152, 219, 0.2)')
   * @param {number} options.padding - Padding around chart (default: 0.1, as fraction of cellSize)
   */
  static drawTimeSeriesGlyph(
    ctx,
    x,
    y,
    timeSeriesData,
    cellSize,
    options = {}
  ) {
    if (!timeSeriesData || timeSeriesData.length === 0) return;

    const {
      lineColor = '#3498db',
      pointColor = '#e74c3c',
      lineWidth = 2,
      pointRadius = 2,
      showPoints = true,
      showArea = false,
      areaColor = 'rgba(52, 152, 219, 0.2)',
      padding = 0.1,
    } = options;

    // Filter out null/undefined values and sort by year
    const validData = timeSeriesData
      .filter((d) => d.value != null && !isNaN(d.value))
      .sort((a, b) => a.year - b.year);

    if (validData.length === 0) return;

    // Calculate chart dimensions
    const chartWidth = cellSize * (1 - 2 * padding);
    const chartHeight = cellSize * (1 - 2 * padding);
    const chartX = x - chartWidth / 2;
    const chartY = y - chartHeight / 2;

    // Find min/max values for scaling
    const values = validData.map((d) => d.value);
    const minValue = Math.min(...values);
    const maxValue = Math.max(...values);
    const valueRange = maxValue - minValue || 1; // Avoid division by zero

    // Calculate year range
    const years = validData.map((d) => d.year);
    const minYear = Math.min(...years);
    const maxYear = Math.max(...years);
    const yearRange = maxYear - minYear || 1;

    // Map data points to pixel coordinates
    const points = validData.map((d) => {
      const px = chartX + ((d.year - minYear) / yearRange) * chartWidth;
      const py =
        chartY +
        chartHeight -
        ((d.value - minValue) / valueRange) * chartHeight;
      return { px, py, value: d.value, year: d.year };
    });

    // Draw area under line if requested
    if (showArea && points.length > 0) {
      ctx.fillStyle = areaColor;
      ctx.beginPath();
      ctx.moveTo(chartX, chartY + chartHeight);
      points.forEach((p) => ctx.lineTo(p.px, p.py));
      ctx.lineTo(points[points.length - 1].px, chartY + chartHeight);
      ctx.closePath();
      ctx.fill();
    }

    // Draw line
    if (points.length > 1) {
      ctx.strokeStyle = lineColor;
      ctx.lineWidth = lineWidth;
      ctx.beginPath();
      ctx.moveTo(points[0].px, points[0].py);
      for (let i = 1; i < points.length; i++) {
        ctx.lineTo(points[i].px, points[i].py);
      }
      ctx.stroke();
    }

    // Draw data points
    if (showPoints) {
      ctx.fillStyle = pointColor;
      points.forEach((p) => {
        ctx.beginPath();
        ctx.arc(p.px, p.py, pointRadius, 0, 2 * Math.PI);
        ctx.fill();
      });
    }
  }
}

/**
 * GlyphRegistry.js
 * Simple registry for glyph plugins.
 * Plugins are plain JS objects with a `draw(ctx, x, y, normalizedValue, cellInfo, config)` method.
 */


const _registry$1 = new Map();

const GlyphRegistry = {
  register(name, plugin, { overwrite = false } = {}) {
    if (!name || typeof name !== 'string') {
      throw new Error('GlyphRegistry.register: name must be a non-empty string');
    }
    if (!plugin || typeof plugin.draw !== 'function') {
      throw new Error('GlyphRegistry.register: plugin must have a draw(ctx, x, y, normalizedValue, cellInfo, config) method');
    }
    if (_registry$1.has(name) && !overwrite) {
      throw new Error(`GlyphRegistry: plugin with name "${name}" already exists`);
    }
    _registry$1.set(name, plugin);
  },

  get(name) {
    return _registry$1.get(name);
  },

  has(name) {
    return _registry$1.has(name);
  },

  list() {
    return Array.from(_registry$1.keys());
  },

  unregister(name) {
    return _registry$1.delete(name);
  },

  clear() {
    _registry$1.clear();
  },
};

// Register a few built-in wrappers for convenience. These are thin adapters
// around the existing GlyphUtilities methods so they can be referenced by name.
function _registerBuiltins$1() {
  try {
    GlyphRegistry.register('circle', {
      draw(ctx, x, y, normalizedValue, cellInfo, config = {}) {
        const radius = config.radius || cellInfo.glyphRadius || (cellInfo.cellSize || 10) * 0.4;
        const color = config.color || (config.colorScale ? config.colorScale(normalizedValue) : '#ff6b6b');
        const alpha = config.alpha != null ? config.alpha : 0.8;
        GlyphUtilities.drawCircleGlyph(ctx, x, y, radius, color, alpha);
      },
    });

    GlyphRegistry.register('bar', {
      draw(ctx, x, y, normalizedValue, cellInfo, config = {}) {
        const values = config.values || (cellInfo.cellData || []).map((d) => (d.weight || 1));
        const maxValue = config.maxValue || Math.max(...values, 1);
        const cellSize = cellInfo.cellSize || 20;
        GlyphUtilities.drawBarGlyph(ctx, x, y, values, maxValue, cellSize, config.colors);
      },
    });

    GlyphRegistry.register('pie', {
      draw(ctx, x, y, normalizedValue, cellInfo, config = {}) {
        const values = config.values || (cellInfo.cellData || []).map((d) => (d.weight || 1));
        const radius = config.radius || (cellInfo.glyphRadius || (cellInfo.cellSize || 20) * 0.4);
        GlyphUtilities.drawPieGlyph(ctx, x, y, values, radius, config.colors);
      },
    });

    GlyphRegistry.register('heatmap', {
      draw(ctx, x, y, normalizedValue, cellInfo, config = {}) {
        const radius = config.radius || (cellInfo.glyphRadius || (cellInfo.cellSize || 20) * 0.4);
        const colorScale = config.colorScale || ((v) => `rgba(255,0,0,${Math.min(0.9, v)})`);
        GlyphUtilities.drawHeatmapGlyph(ctx, x, y, radius, normalizedValue, colorScale);
      },
    });
  } catch (e) {
    // Defensive: registry may already contain these during hot reloads
    Logger.warn('GlyphRegistry: error registering built-ins', e);
  }
}

_registerBuiltins$1();

/**
 * GlyphController.js
 * Manages glyph plugin lifecycle and draw callback resolution.
 */


class GlyphController {
  constructor(layer) {
    this.layer = layer;
    this.instance = null;
  }

  init(config) {
    if (!config?.glyph) return;

    try {
      const plugin = GlyphRegistry.get(config.glyph);
      if (plugin && typeof plugin.init === 'function') {
        this.instance = plugin.init({
          layer: this.layer,
          config: config.glyphConfig || {},
        }) || null;
      }
    } catch (error) {
      Logger.error(`Glyph plugin init failed for "${config.glyph}":`, error);
      this.instance = null;
    }
  }

  destroy(config) {
    if (!config?.glyph) return;

    try {
      const plugin = GlyphRegistry.get(config.glyph);
      if (this.instance && typeof this.instance.destroy === 'function') {
        this.instance.destroy();
      } else if (plugin && typeof plugin.destroy === 'function') {
        plugin.destroy({ layer: this.layer });
      }
    } catch (error) {
      Logger.error(`Glyph plugin destroy failed for "${config.glyph}":`, error);
    } finally {
      this.instance = null;
    }
  }

  getDrawCallback(config) {
    if (config?.onDrawCell) {
      return config.onDrawCell;
    }

    if (!config?.glyph) {
      return null;
    }

    const plugin = GlyphRegistry.get(config.glyph);
    if (!plugin || typeof plugin.draw !== 'function') {
      Logger.warn(`Glyph "${config.glyph}" not found in GlyphRegistry`);
      return null;
    }

    const glyphConfig = config.glyphConfig || {};
    return (ctx, x, y, normalizedValue, cellInfo) => {
      try {
        plugin.draw(ctx, x, y, normalizedValue, cellInfo, glyphConfig);
      } catch (error) {
        Logger.error(`Glyph plugin "${config.glyph}" threw an error:`, error);
      }
    };
  }
}

/**
 * AggregationModeRegistry.js
 * Registry for aggregation mode plugins (similar to GlyphRegistry)
 * Manages different aggregation strategies: screen-grid, screen-hex, map-h3, etc.
 */

const _registry = new Map();

const AggregationModeRegistry = {
  /**
   * Register an aggregation mode plugin
   * @param {string} name - Unique mode identifier
   * @param {Object} plugin - Mode plugin object
   * @param {Object} options - { overwrite: false }
   */
  register(name, plugin, { overwrite = false } = {}) {
    if (!name || typeof name !== 'string') {
      throw new Error('AggregationModeRegistry.register: name must be a non-empty string');
    }
    if (!plugin || typeof plugin.aggregate !== 'function') {
      throw new Error('AggregationModeRegistry.register: plugin must have an aggregate() method');
    }
    if (!plugin || typeof plugin.render !== 'function') {
      throw new Error('AggregationModeRegistry.register: plugin must have a render() method');
    }
    if (_registry.has(name) && !overwrite) {
      throw new Error(`AggregationModeRegistry: mode "${name}" already exists`);
    }

    // Validate plugin structure
    const requiredMethods = ['aggregate', 'render', 'getCellAt'];
    for (const method of requiredMethods) {
      if (typeof plugin[method] !== 'function') {
        throw new Error(`AggregationModeRegistry.register: plugin must have ${method}() method`);
      }
    }

    // Set defaults for optional methods
    plugin.name = name;
    plugin.type = plugin.type || 'screen-space';
    plugin.needsUpdateOnMove = plugin.needsUpdateOnMove ?? true;
    plugin.needsUpdateOnZoom = plugin.needsUpdateOnZoom ?? true;
    plugin.getStats = plugin.getStats || (() => ({}));
    plugin.init = plugin.init || (() => null);

    _registry.set(name, plugin);
  },

  /**
   * Get an aggregation mode plugin by name
   * @param {string} name - Mode identifier
   * @returns {Object|null} Plugin object or null if not found
   */
  get(name) {
    return _registry.get(name) || null;
  },

  /**
   * Check if a mode is registered
   * @param {string} name - Mode identifier
   * @returns {boolean} True if mode exists
   */
  has(name) {
    return _registry.has(name);
  },

  /**
   * List all registered mode names
   * @returns {Array<string>} Array of mode names
   */
  list() {
    return Array.from(_registry.keys());
  },

  /**
   * Unregister a mode
   * @param {string} name - Mode identifier
   * @returns {boolean} True if mode was removed
   */
  unregister(name) {
    return _registry.delete(name);
  },

  /**
   * Clear all registered modes (use with caution)
   */
  clear() {
    _registry.clear();
  },
};

/**
 * Projector.js
 * Pure function for projecting geographic coordinates to screen space
 */


class Projector {
  /**
   * Project geographic coordinates to screen space
   * @param {Array} data - Array of data points
   * @param {Function} getPosition - Function to extract [lng, lat] from data point
   * @param {Function} getWeight - Function to extract weight from data point
   * @param {Object} map - MapLibre GL map instance
   * @returns {Array} Array of projected points {x, y, w}
   */
  static projectPoints(data, getPosition, getWeight, map) {
    if (!map || !data || data.length === 0) {
      return [];
    }

    if (typeof getPosition !== 'function') {
      throw new TypeError('Projector.projectPoints: getPosition must be a function');
    }
    if (typeof getWeight !== 'function') {
      throw new TypeError('Projector.projectPoints: getWeight must be a function');
    }

    // Debug: show when enabled
    Logger.log('Projecting points:', {
      dataLength: data.length,
    });

    const projected = data
      .map((d, i) => {
        try {
          const pos = getPosition(d);
            if (!pos || !Array.isArray(pos) || pos.length < 2) {
            Logger.warn(`Projector: skipping point ${i} because getPosition did not return [lng, lat]`, pos);
            return null;
          }

          const [lng, lat] = pos;
          if (typeof lng !== 'number' || typeof lat !== 'number') {
            Logger.warn(`Projector: skipping point ${i} because lng/lat are not numbers`, pos);
            return null;
          }

          const p = map.project([lng, lat]);
          const x = p.x;
          const y = p.y;
          const w = getWeight(d);
          return { x, y, w };
        } catch (e) {
          Logger.warn(`Projector: error projecting point ${i}, skipping`, e);
          return null;
        }
      })
      .filter(Boolean);

    Logger.log('Points projected:', {
      total: projected.length,
      samplePoints: projected.slice(0, 3),
    });

    return projected;
  }

  /**
   * Instance method for convenience when used as a class instance
   */
  constructor(map = null) {
    this.map = map;
  }

  /**
   * Set the map reference
   * @param {Object} map - MapLibre GL map instance
   */
  setMap(map) {
    this.map = map;
  }

  /**
   * Project points using stored map reference
   * @param {Array} data - Data points to project
   * @param {Function} getPosition - Position extractor
   * @param {Function} getWeight - Weight extractor
   * @returns {Array} Projected points
   */
  project(data, getPosition, getWeight) {
    return Projector.projectPoints(data, getPosition, getWeight, this.map);
  }
}

/**
 * ScreenGridMode.js
 * Default rectangular grid aggregation (current behavior)
 * This is the backward-compatible default mode that wraps existing Aggregator/Renderer logic
 */


const ScreenGridMode = {
  name: 'screen-grid',
  type: 'screen-space',

  /**
   * Initialize the mode (no-op for screen-grid)
   * @param {Object} options - Mode-specific configuration
   * @param {Object} map - MapLibre map instance
   * @returns {Object|null} Optional instance state
   */
  init(options, map) {
    return null;
  },

  /**
   * Aggregate data points into a rectangular grid
   * @param {Array} data - Original data array
   * @param {Function} getPosition - Position extractor function
   * @param {Function} getWeight - Weight extractor function
   * @param {Object} map - MapLibre map instance
   * @param {Object} config - Layer configuration
   * @returns {Object} Aggregation result
   */
  aggregate(data, getPosition, getWeight, map, config) {
    // Use existing projection and aggregation logic
    const projectedPoints = Projector.projectPoints(data, getPosition, getWeight, map);
    const { width, height } = config.displaySize || { 
      width: map.getCanvas().width, 
      height: map.getCanvas().height 
    };
    
    return Aggregator.aggregate(
      projectedPoints,
      data,
      width,
      height,
      config.cellSizePixels,
      config.aggregationFunction, // Pass aggregation function
      config.onAfterAggregate, // Pass post-aggregation hook
      {
        aggregationMode: config.aggregationMode || 'screen-grid',
        normalizationFunction: config.normalizationFunction || 'max-local',
        zoomLevel: map?.getZoom?.() ?? null
      }
    );
  },

  /**
   * Render aggregated grid cells to canvas
   * @param {Object} aggregationResult - Result from aggregate()
   * @param {CanvasRenderingContext2D} ctx - Canvas 2D context
   * @param {Object} config - Layer configuration (colorScale, enableGlyphs, etc.)
   * @param {Object} map - MapLibre map instance (not used for screen-space)
   */
  render(aggregationResult, ctx, config, map) {
    // Current zoom level for context
    const zoomLevel = map ? map.getZoom() : 0;
    
    // Check if a cell is currently hovered (assuming we can track this)
    // For now, we'll pass it if it's available in the config/state
    const hoveredIndex = config._hoveredIndex !== undefined ? config._hoveredIndex : -1;

    // Use existing renderer
    Renderer.render(aggregationResult, ctx, {
      colorScale: config.colorScale,
      enableGlyphs: config.enableGlyphs || Boolean(config.onDrawCell),
      onDrawCell: config.onDrawCell,
      glyphSize: config.glyphSize,
      showBackground: config.showBackground, // Pass showBackground to renderer
      normalizationFunction: config.normalizationFunction, // Pass normalization function
      normalizationContext: config.normalizationContext, // Pass normalization context
      zoomLevel,
      hoveredIndex
    });
  },

  /**
   * Get cell at screen coordinates (for hover/click events)
   * @param {Object} point - {x, y} screen coordinates
   * @param {Object} aggregationResult - Current aggregation result
   * @param {Object} map - MapLibre map instance (not used for screen-space)
   * @returns {Object|null} Cell information or null
   */
  getCellAt(point, aggregationResult, map) {
    const engine = new CellQueryEngine();
    engine.setAggregationResult(aggregationResult);
    return engine.getCellAt(point);
  },

  /**
   * Check if aggregation needs to update on map move
   * @returns {boolean} true if mode needs re-aggregation on pan
   */
  needsUpdateOnMove() {
    return true;
  },

  /**
   * Check if aggregation needs to update on map zoom
   * @returns {boolean} true if mode needs re-aggregation on zoom
   */
  needsUpdateOnZoom() {
    return true;
  },

  /**
   * Get statistics about aggregation result
   * @param {Object} aggregationResult - Aggregation result
   * @returns {Object} Statistics object
   */
  getStats(aggregationResult) {
    return Aggregator.getStats(aggregationResult);
  },
};

/**
 * ScreenHexMode.js
 * Hexagonal tessellation in screen space
 * Aggregates points into hexagonal cells using offset coordinate system
 */


// Pack axial hex coords (q, r) into a single NUMERIC key. Screen-space panning
// re-aggregates every frame, and a numeric Map key avoids the per-point string
// allocation + string hashing the old `${q},${r}` key incurred (measurably
// cheaper on dense datasets). OFFSET keeps negative q/r non-negative; STRIDE is
// wider than any on-screen hex-coordinate range, so packing is collision-free
// and the result stays a safe integer.
const HEX_OFFSET = 1 << 15;   // 32768
const HEX_STRIDE = 1 << 16;   // 65536
const packHex = (q, r) => (q + HEX_OFFSET) * HEX_STRIDE + (r + HEX_OFFSET);
const unpackHex = (key) => ({ q: Math.floor(key / HEX_STRIDE) - HEX_OFFSET, r: (key % HEX_STRIDE) - HEX_OFFSET });

const ScreenHexMode = {
  name: 'screen-hex',
  type: 'screen-space',

  /**
   * Initialize the mode (no-op for screen-hex)
   * @param {Object} options - Mode-specific configuration
   * @param {Object} map - MapLibre map instance
   * @returns {Object|null} Optional instance state
   */
  init(options, map) {
    return null;
  },

  /**
   * Aggregate data points into hexagonal grid cells
   * @param {Array} data - Original data array
   * @param {Function} getPosition - Position extractor function
   * @param {Function} getWeight - Weight extractor function
   * @param {Object} map - MapLibre map instance
   * @param {Object} config - Layer configuration
   * @returns {Object} Aggregation result
   */
  aggregate(data, getPosition, getWeight, map, config) {
    const projectedPoints = Projector.projectPoints(data, getPosition, getWeight, map);
    const { width, height } = config.displaySize || { 
      width: map.getCanvas().width, 
      height: map.getCanvas().height 
    };
    const hexSize = config.hexSize || config.cellSizePixels || 50;

    // Hexagonal grid parameters
    // Using flat-top hexagon orientation
    const hexRadius = hexSize / 2;
    
    // Get aggregation function (default to sum for backward compatibility)
    const aggFn = config.aggregationFunction
      ? (AggregationFunctionRegistry.get(config.aggregationFunction) || config.aggregationFunction)
      : AggregationFunctions.sum;

    // Sparse storage keyed by a numeric hex key (see packHex). One pass over
    // points; reuse the bucket reference instead of has()+get().
    const hexCellData = new Map(); // numericKey -> array of records

    for (let i = 0; i < projectedPoints.length; i++) {
      const p = projectedPoints[i];

      // Convert pixel coordinates to axial hex coordinates (q, r), flat-top.
      const q = Math.round((Math.sqrt(3) / 3 * p.x - 1 / 3 * p.y) / hexRadius);
      const r = Math.round((2 / 3 * p.y) / hexRadius);
      const hexKey = packHex(q, r);

      let bucket = hexCellData.get(hexKey);
      if (bucket === undefined) { bucket = []; hexCellData.set(hexKey, bucket); }
      bucket.push({
        data: data[i],
        weight: p.w,
        projectedX: p.x,
        projectedY: p.y,
      });
    }

    // Single pass over populated cells: aggregate and build the parallel output
    // arrays, the hexCoords, and the O(1) key->index map together (no
    // intermediate entries array or repeated .map() passes). `maxValue` (numeric
    // max) is captured here so getCellAt need not rescan the grid.
    const grid = [];
    const cellData = [];
    const customData = [];
    const hexCoords = [];
    const hexIndex = new Map();
    const hasAfter = typeof config.onAfterAggregate === 'function';
    let maxValue = 0;

    for (const [hexKey, bucket] of hexCellData.entries()) {
      if (bucket.length === 0) continue;
      const value = aggFn(bucket);
      const idx = grid.length;
      const coords = unpackHex(hexKey);
      grid.push(value);
      cellData.push(bucket);
      hexCoords.push(coords);
      hexIndex.set(hexKey, idx);
      // Preserve the onAfterAggregate contract: pass the string "q,r" key (as
      // before) rather than leaking the internal numeric key.
      customData.push(hasAfter ? config.onAfterAggregate(bucket, value, `${coords.q},${coords.r}`, grid) : null);
      if (typeof value === 'number' && value > maxValue) maxValue = value;
    }

    const result = {
      grid,
      cellData,
      customData,
      hexCoords,
      hexIndex,
      maxValue,
      hexSize,
      hexRadius,
      width,
      height,
      type: 'hex',
    };

    // Semantic cells attached lazily (see SemanticCellSummarizer.attachLazy):
    // built on first access, never during the per-frame default render path.
    return SemanticCellSummarizer.attachLazy(result, {
      aggregationMode: config.aggregationMode || 'screen-hex',
      normalizationFunction: config.normalizationFunction || 'max-local',
      zoomLevel: map?.getZoom?.() ?? null
    });
  },

  /**
   * Render aggregated hex cells to canvas
   * @param {Object} aggregationResult - Result from aggregate()
   * @param {CanvasRenderingContext2D} ctx - Canvas 2D context
   * @param {Object} config - Layer configuration (colorScale, enableGlyphs, etc.)
   * @param {Object} map - MapLibre map instance (not used for screen-space)
   */
  render(aggregationResult, ctx, config, map) {
    // `cells` is a lazy getter on the result; do not destructure it eagerly or
    // every semantic cell would be built each frame. Access it per cell only
    // when a glyph callback is active (see below).
    const { grid, hexCoords, hexRadius, cellData } = aggregationResult;
    const glyphsActive = config.enableGlyphs && !!config.onDrawCell;

    ctx.clearRect(0, 0, aggregationResult.width, aggregationResult.height);

    // Merge aggregationModeConfig into render config
    const renderConfig = {
      ...config,
      ...(aggregationResult.aggregationModeConfig || {}),
    };

    // Get normalization function (default to max-local for backward compatibility)
    const normFn = config.normalizationFunction
      ? (NormalizationFunctionRegistry.get(config.normalizationFunction) || config.normalizationFunction)
      : NormalizationFunctions.maxLocal;

    // Compute stats for normalization context (point-count based, so cells
    // that aggregate to 0 or negative values still render). Skip the per-frame
    // sort unless the active normalization consumes sortedValues (percentile).
    const stats = Renderer.computeStats(grid, cellData, {
      needsSorted: Renderer._needsSortedValues(normFn),
    });
    const normContext = {
      ...stats,
      ...(config.normalizationContext || {}),
    };

    for (let i = 0; i < grid.length; i++) {
      const val = grid[i];
      // Hex grid is sparse: every entry was created from at least one point,
      // so gate on point count rather than value > 0
      if (!cellData[i] || cellData[i].length === 0) continue;

      const { q, r } = hexCoords[i];

      // Normalize value using normalization function
      const cellValue = typeof val === 'number'
        ? val
        : (val && typeof val === 'object'
          ? (val.value !== undefined ? val.value : Object.values(val).find(v => typeof v === 'number') || 0)
          : 0);

      let normVal = normFn(grid, cellValue, i, normContext);

      // Skip if normalization result is not a number
      if (typeof normVal !== 'number' || isNaN(normVal)) {
        continue;
      }

      // Clamp so colorScale/onDrawCell always receive a value in [0, 1]
      normVal = Math.min(1, Math.max(0, normVal));

      // Convert hex coordinates to pixel coordinates (flat-top hexagon)
      const x = hexRadius * (Math.sqrt(3) * q + Math.sqrt(3) / 2 * r);
      const y = hexRadius * (3 / 2 * r);

      // Draw hexagon with merged config
      this._drawHexagon(
        ctx,
        x,
        y,
        hexRadius,
        normVal,
        renderConfig,
        cellData[i],
        glyphsActive && aggregationResult.cellAt ? aggregationResult.cellAt(i) : null,
        hexCoords[i],
        i,
        val
      );
    }
  },

  /**
   * Draw a single hexagon
   * @param {CanvasRenderingContext2D} ctx - Canvas context
   * @param {number} centerX - X coordinate of hexagon center
   * @param {number} centerY - Y coordinate of hexagon center
   * @param {number} radius - Hexagon radius
   * @param {number} normVal - Normalized value (0-1)
   * @param {Object} config - Render configuration
   * @param {Array} cellDataArray - Array of cell data
   */
  _drawHexagon(
    ctx,
    centerX,
    centerY,
    radius,
    normVal,
    config,
    cellDataArray,
    semanticCell,
    hexCoords,
    cellIndex,
    value
  ) {
    ctx.beginPath();
    // Draw flat-top hexagon (6 vertices)
    for (let i = 0; i < 6; i++) {
      const angle = (Math.PI / 3) * i - Math.PI / 6; // Start at -30 degrees for flat-top
      const x = centerX + radius * Math.cos(angle);
      const y = centerY + radius * Math.sin(angle);
      if (i === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.closePath();

    // Always draw background if showBackground is enabled or if glyphs are not enabled
    const showBackground = config.showBackground !== false; // Default to true
    const drawBackground = !config.enableGlyphs || (config.enableGlyphs && showBackground);
    
    if (drawBackground) {
      const [r, g, b, a] = config.colorScale(normVal);
      // Reduce opacity slightly when glyphs are enabled to make them stand out
      const opacity = config.enableGlyphs ? a * 0.6 : a;
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${opacity / 255})`;
      ctx.fill();
    }

    // Draw glyphs on top if enabled
    if (config.enableGlyphs && config.onDrawCell) {
      const glyphRadius = radius * (config.glyphSize || 0.8);
      // The semantic cell already carries cellData/cellSize/hexCoords/index/
      // center/value; populate the per-draw fields in place and pass it directly
      // (no per-glyph allocation). Falls back to a plain object if absent.
      const cellArg = semanticCell
        ? semanticCell.withRenderState(normVal, glyphRadius, false, undefined, undefined)
        : {
            cellData: cellDataArray, cellSize: radius * 2, glyphRadius, hexCoords,
            index: cellIndex, center: { x: centerX, y: centerY }, value, normalizedValue: normVal,
          };
      config.onDrawCell(ctx, centerX, centerY, normVal, cellArg);
    }
  },

  /**
   * Get cell at screen coordinates (for hover/click events)
   * @param {Object} point - {x, y} screen coordinates
   * @param {Object} aggregationResult - Current aggregation result
   * @param {Object} map - MapLibre map instance (not used for screen-space)
   * @returns {Object|null} Cell information or null
   */
  getCellAt(point, aggregationResult, map) {
    const { hexCoords, hexRadius, hexIndex } = aggregationResult;
    const { x, y } = point;

    // Convert screen coordinates to hex coordinates (matching aggregate formula)
    const q = Math.round((Math.sqrt(3) / 3 * x - 1 / 3 * y) / hexRadius);
    const r = Math.round((2 / 3 * y) / hexRadius);
    const hexKey = packHex(q, r);

    // O(1) lookup via the precomputed key->index map (falls back to a linear
    // scan only for results produced before hexIndex existed).
    const index = hexIndex
      ? (hexIndex.has(hexKey) ? hexIndex.get(hexKey) : -1)
      : hexCoords.findIndex((c) => c.q === q && c.r === r);
    if (index === -1) return null;

    const points = aggregationResult.cellData[index];
    if (!points || points.length === 0) return null;

    const { q: cellQ, r: cellR } = hexCoords[index];
    const centerX = hexRadius * (Math.sqrt(3) * cellQ + Math.sqrt(3) / 2 * cellR);
    const centerY = hexRadius * (3 / 2 * cellR);

    // Use the precomputed numeric max (O(1)); loop only as a fallback for
    // older results. Avoids Math.max(...grid) (stack overflow on large grids).
    let maxValue = aggregationResult.maxValue;
    if (maxValue === undefined) {
      maxValue = 0;
      for (const v of aggregationResult.grid) {
        if (typeof v === 'number' && v > maxValue) maxValue = v;
      }
    }

    // Use the per-cell lazy accessor, not `cells` — that would build a
    // SemanticCell for every populated hex in the grid just to answer this
    // single-point query, which is expensive on every hover/click.
    const semanticCell = aggregationResult.cellAt ? aggregationResult.cellAt(index) : null;

    // Inherit from the semantic cell via Object.create rather than spreading it:
    // its `measures`/`reliability` are prototype getters (see
    // SemanticCellSummarizer), and a spread would silently drop them — the exact
    // anti-pattern AGENTS.md forbids. Query-specific fields are layered on top.
    return Object.assign(Object.create(semanticCell || null), {
      index,
      value: aggregationResult.grid[index],
      normalizedValue: aggregationResult.grid[index] / (maxValue || 1),
      cellData: points,
      hexCoords: { q: cellQ, r: cellR },
      center: { x: centerX, y: centerY },
    });
  },

  /**
   * Check if aggregation needs to update on map move
   * @returns {boolean} true if mode needs re-aggregation on pan
   */
  needsUpdateOnMove() {
    return true;
  },

  /**
   * Check if aggregation needs to update on map zoom
   * @returns {boolean} true if mode needs re-aggregation on zoom
   */
  needsUpdateOnZoom() {
    return true;
  },

  /**
   * Get statistics about aggregation result
   * @param {Object} aggregationResult - Aggregation result
   * @returns {Object} Statistics object
   */
  getStats(aggregationResult) {
    return Aggregator.getStats(aggregationResult);
  },
};

/**
 * index.js
 * Register all built-in aggregation modes
 */


// Register built-in modes
function _registerBuiltins() {
  try {
    AggregationModeRegistry.register('screen-grid', ScreenGridMode, { overwrite: true });
    AggregationModeRegistry.register('screen-hex', ScreenHexMode, { overwrite: true });
  } catch (e) {
    // Defensive: registry may already contain these during hot reloads
    Logger.warn('AggregationModeRegistry: error registering built-ins', e);
  }
}

_registerBuiltins();

/**
 * AggregationController.js
 * Coordinates aggregation mode lifecycle, aggregation, rendering, and stats.
 */


class AggregationController {
  constructor() {
    this.modePlugin = null;
    this.modeInstance = null;
  }

  init(config, map) {
    const modeName = config.aggregationMode || 'screen-grid';
    const modePlugin = AggregationModeRegistry.get(modeName);

    if (!modePlugin) {
      const error = `AggregationModeRegistry: mode "${modeName}" not found. Available modes: ${AggregationModeRegistry.list().join(', ')}`;
      Logger.error('[AggregationController]', error);
      throw new Error(error);
    }

    this.modePlugin = modePlugin;

    if (typeof modePlugin.init === 'function') {
      try {
        this.modeInstance = modePlugin.init(
          config.aggregationModeConfig || {},
          map
        );
      } catch (error) {
        Logger.error(`[AggregationController] AggregationMode "${modeName}" init failed:`, error);
        this.modeInstance = null;
      }
    }
  }

  destroy() {
    if (this.modeInstance && typeof this.modeInstance.destroy === 'function') {
      try {
        this.modeInstance.destroy();
      } catch (error) {
        Logger.error('Error destroying aggregation mode instance:', error);
      }
    }

    this.modeInstance = null;
    this.modePlugin = null;
  }

  ensureMode(config, map) {
    if (!this.modePlugin) {
      this.init(config, map);
    }

    return this.modePlugin;
  }

  aggregate(data, getPosition, getWeight, map, config, displaySize) {
    const modePlugin = this.ensureMode(config, map);
    const modeConfig = {
      ...config.aggregationModeConfig,
      cellSizePixels: config.cellSizePixels,
      displaySize,
      aggregationFunction: config.aggregationFunction,
      onAfterAggregate: config.onAfterAggregate,
    };

    const gridData = modePlugin.aggregate(
      data,
      getPosition,
      getWeight,
      map,
      modeConfig
    );

    if (gridData && config.aggregationModeConfig) {
      gridData.aggregationModeConfig = config.aggregationModeConfig;
    }

    return gridData;
  }

  render(gridData, ctx, config, map) {
    const modePlugin = this.ensureMode(config, map);
    modePlugin.render(gridData, ctx, config, map);
  }

  getCellAt(point, gridData, map) {
    if (!gridData || !this.modePlugin) {
      return null;
    }

    return this.modePlugin.getCellAt(point, gridData, map);
  }

  getStats(gridData, fallbackAggregator) {
    if (!gridData) return null;

    if (this.modePlugin && typeof this.modePlugin.getStats === 'function') {
      return this.modePlugin.getStats(gridData);
    }

    return fallbackAggregator.getStats(gridData);
  }

  needsUpdateOnMove() {
    return this.modePlugin?.needsUpdateOnMove?.() ?? true;
  }

  needsUpdateOnZoom() {
    return this.modePlugin?.needsUpdateOnZoom?.() ?? true;
  }

  isScreenSpace() {
    return this.modePlugin?.type === 'screen-space';
  }
}

/**
 * PointStrategy.js
 * Pass-through strategy for Point/MultiPoint features
 */


class PointStrategy {
  /**
   * Place anchors using point pass-through strategy
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config (unused for point strategy)
   * @param {Object} map - MapLibre map instance (unused)
   * @returns {Array} Array of anchors
   */
  static place(features, config, map = null) {
    const anchors = [];

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('PointStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        switch (geometry.type) {
          case 'Point':
            anchors.push({
              position: geometry.coordinates,
              featureId,
              props,
              weight: props.weight || 1
            });
            break;

          case 'MultiPoint':
            for (const coord of geometry.coordinates) {
              anchors.push({
                position: coord,
                featureId,
                props,
                weight: props.weight || 1
              });
            }
            break;

          default:
            // For non-point geometries, skip with warning
            Logger.warn(`PointStrategy: geometry type '${geometry.type}' is not a point. Skipping feature id=${featureId}.`);
            break;
        }
      } catch (error) {
        Logger.warn(`PointStrategy: error processing feature id=${featureId}, skipping:`, error);
      }
    }

    return anchors;
  }
}

/**
 * GeometryUtils.js
 * Pure geometry utility functions for computing centroids, distances, etc.
 */

class GeometryUtils {
  /**
   * Compute centroid of a point array
   * @param {Array} coordinates - Array of [lng, lat] coordinates
   * @returns {Array} [lng, lat] centroid
   */
  static centroidOfPoints(coordinates) {
    if (!coordinates || coordinates.length === 0) {
      throw new Error('centroidOfPoints: coordinates array is empty');
    }

    let sumLng = 0;
    let sumLat = 0;
    for (const [lng, lat] of coordinates) {
      sumLng += lng;
      sumLat += lat;
    }

    return [sumLng / coordinates.length, sumLat / coordinates.length];
  }

  /**
   * Compute centroid of a line (midpoint of total length)
   * @param {Array} coordinates - Array of [lng, lat] coordinates
   * @returns {Array} [lng, lat] centroid
   */
  static centroidOfLine(coordinates) {
    if (!coordinates || coordinates.length === 0) {
      throw new Error('centroidOfLine: coordinates array is empty');
    }

    if (coordinates.length === 1) {
      return coordinates[0];
    }

    // For simplicity, use midpoint of first and last point
    // A more accurate approach would compute weighted midpoint by segment lengths
    const first = coordinates[0];
    const last = coordinates[coordinates.length - 1];
    return [
      (first[0] + last[0]) / 2,
      (first[1] + last[1]) / 2
    ];
  }

  /**
   * Compute centroid of a polygon (using exterior ring only)
   * @param {Array} coordinates - Exterior ring coordinates [[lng, lat], ...]
   * @returns {Array} [lng, lat] centroid
   */
  static centroidOfPolygon(coordinates) {
    if (!coordinates || coordinates.length < 3) {
      throw new Error('centroidOfPolygon: polygon must have at least 3 vertices');
    }

    // Simple centroid: average of all vertices
    // Note: This is not the true geometric centroid (area-weighted),
    // but it's fast and sufficient for many use cases
    let sumLng = 0;
    let sumLat = 0;
    let count = 0;

    // Exclude last point if it's duplicate of first (closed ring)
    const coords = coordinates[0][0] === coordinates[coordinates.length - 1][0] &&
                    coordinates[0][1] === coordinates[coordinates.length - 1][1]
      ? coordinates.slice(0, -1)
      : coordinates;

    for (const [lng, lat] of coords) {
      sumLng += lng;
      sumLat += lat;
      count++;
    }

    if (count === 0) {
      throw new Error('centroidOfPolygon: no valid coordinates');
    }

    return [sumLng / count, sumLat / count];
  }

  /**
   * Calculate distance between two points in meters (Haversine formula)
   * @param {Array} point1 - [lng, lat]
   * @param {Array} point2 - [lng, lat]
   * @returns {number} Distance in meters
   */
  static distanceMeters(point1, point2) {
    const [lng1, lat1] = point1;
    const [lng2, lat2] = point2;

    const R = 6371000; // Earth radius in meters
    const dLat = (lat2 - lat1) * Math.PI / 180;
    const dLng = (lng2 - lng1) * Math.PI / 180;

    const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
              Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
              Math.sin(dLng / 2) * Math.sin(dLng / 2);

    const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    return R * c;
  }

  /**
   * Calculate approximate meters per pixel at a given zoom and latitude
   * @param {number} zoom - Map zoom level
   * @param {number} lat - Latitude in degrees
   * @returns {number} Meters per pixel
   */
  static metersPerPixel(zoom, lat) {
    const earthCircumference = 40075017; // meters
    const latRad = lat * Math.PI / 180;
    const metersPerPixelAtEquator = earthCircumference / (256 * Math.pow(2, zoom));
    return metersPerPixelAtEquator / Math.cos(latRad);
  }

  /**
   * Convert pixels to meters at a given zoom and latitude
   * @param {number} pixels - Pixel distance
   * @param {number} zoom - Map zoom level
   * @param {number} lat - Latitude in degrees
   * @returns {number} Meters
   */
  static pixelsToMeters(pixels, zoom, lat) {
    return pixels * GeometryUtils.metersPerPixel(zoom, lat);
  }

  /**
   * Convert meters to pixels at a given zoom and latitude
   * @param {number} meters - Meter distance
   * @param {number} zoom - Map zoom level
   * @param {number} lat - Latitude in degrees
   * @returns {number} Pixels
   */
  static metersToPixels(meters, zoom, lat) {
    return meters / GeometryUtils.metersPerPixel(zoom, lat);
  }

  /**
   * Check if a point is inside a polygon using ray-casting algorithm
   * @param {Array} point - [lng, lat]
   * @param {Array} polygon - Array of [lng, lat] coordinates (exterior ring)
   * @returns {boolean} True if point is inside polygon
   */
  static pointInPolygon(point, polygon) {
    const [x, y] = point;
    let inside = false;

    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const [xi, yi] = polygon[i];
      const [xj, yj] = polygon[j];

      const intersect = ((yi > y) !== (yj > y)) &&
                        (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
      if (intersect) inside = !inside;
    }

    return inside;
  }

  /**
   * Check if a point is inside a polygon with holes
   * @param {Array} point - [lng, lat]
   * @param {Array} exteriorRing - Exterior ring coordinates
   * @param {Array} holes - Array of hole rings (optional)
   * @returns {boolean} True if point is inside exterior and not in any hole
   */
  static pointInPolygonWithHoles(point, exteriorRing, holes = []) {
    // Must be inside exterior ring
    if (!GeometryUtils.pointInPolygon(point, exteriorRing)) {
      return false;
    }

    // Must not be inside any hole
    for (const hole of holes) {
      if (GeometryUtils.pointInPolygon(point, hole)) {
        return false;
      }
    }

    return true;
  }

  /**
   * Get bounding box of a polygon
   * @param {Array} polygon - Array of [lng, lat] coordinates
   * @returns {Object} {minLng, minLat, maxLng, maxLat}
   */
  static getBoundingBox(polygon) {
    let minLng = Infinity;
    let minLat = Infinity;
    let maxLng = -Infinity;
    let maxLat = -Infinity;

    for (const [lng, lat] of polygon) {
      minLng = Math.min(minLng, lng);
      minLat = Math.min(minLat, lat);
      maxLng = Math.max(maxLng, lng);
      maxLat = Math.max(maxLat, lat);
    }

    return { minLng, minLat, maxLng, maxLat };
  }

  /**
   * Generate a grid of points within a bounding box at geodesic spacing
   * @param {Object} bbox - {minLng, minLat, maxLng, maxLat}
   * @param {number} spacingMeters - Spacing in meters
   * @param {number} centerLat - Latitude for spacing calculation (use center of bbox)
   * @returns {Array} Array of [lng, lat] grid points
   */
  static generateGeodesicGrid(bbox, spacingMeters, centerLat) {
    const { minLng, minLat, maxLng, maxLat } = bbox;

    // Calculate spacing in degrees (approximate)
    const metersPerDegreeLat = 111320; // meters per degree latitude (constant)
    const metersPerDegreeLng = 111320 * Math.cos(centerLat * Math.PI / 180);

    const spacingLat = spacingMeters / metersPerDegreeLat;
    const spacingLng = spacingMeters / metersPerDegreeLng;

    const points = [];
    let lat = minLat;
    while (lat <= maxLat) {
      let lng = minLng;
      while (lng <= maxLng) {
        points.push([lng, lat]);
        lng += spacingLng;
      }
      lat += spacingLat;
    }

    return points;
  }
}

/**
 * CentroidStrategy.js
 * Places one anchor per feature at its centroid
 */


class CentroidStrategy {
  /**
   * Place anchors using centroid strategy
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config
   * @param {Object} map - MapLibre map instance (optional, for view-dependent operations)
   * @returns {Array} Array of anchors: { position: [lng, lat], featureId, props, weight? }
   */
  static place(features, config, map = null) {
    const anchors = [];
    const partition = config.partition || 'union';

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('CentroidStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        let positions = [];

        switch (geometry.type) {
          case 'Point':
            positions = [geometry.coordinates];
            break;

          case 'MultiPoint':
            if (partition === 'per-part') {
              positions = geometry.coordinates.map(coord => coord);
            } else {
              // Union: use centroid of all points
              positions = [[GeometryUtils.centroidOfPoints(geometry.coordinates)]];
            }
            break;

          case 'LineString':
            positions = [[GeometryUtils.centroidOfLine(geometry.coordinates)]];
            break;

          case 'MultiLineString':
            if (partition === 'per-part') {
              positions = geometry.coordinates.map(coords => [GeometryUtils.centroidOfLine(coords)]);
            } else {
              // Union: combine all lines and compute centroid
              const allCoords = geometry.coordinates.flat();
              positions = [[GeometryUtils.centroidOfLine(allCoords)]];
            }
            break;

          case 'Polygon':
            positions = [[GeometryUtils.centroidOfPolygon(geometry.coordinates[0])]];
            break;

          case 'MultiPolygon':
            if (partition === 'per-part') {
              positions = geometry.coordinates.map(polygon => [
                GeometryUtils.centroidOfPolygon(polygon[0])
              ]);
            } else {
              // Union: compute centroid of all polygons combined
              // For simplicity, use centroid of first polygon's exterior ring
              // A more accurate approach would compute weighted centroid by area
              positions = [[GeometryUtils.centroidOfPolygon(geometry.coordinates[0][0])]];
            }
            break;

          default:
            Logger.warn(`CentroidStrategy: unsupported geometry type '${geometry.type}'. Skipping feature id=${featureId}.`);
            continue;
        }

        // Create anchors from positions
        for (const [lng, lat] of positions) {
          if (typeof lng === 'number' && typeof lat === 'number' && isFinite(lng) && isFinite(lat)) {
            anchors.push({
              position: [lng, lat],
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        }
      } catch (error) {
        Logger.warn(`CentroidStrategy: error processing feature id=${featureId}, skipping:`, error);
      }
    }

    return anchors;
  }
}

/**
 * LineSampleStrategy.js
 * Samples points along lines at regular intervals
 */


class LineSampleStrategy {
  /**
   * Place anchors by sampling along lines
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config
   * @param {Object} map - MapLibre map instance (for zoom/lat-dependent spacing)
   * @returns {Array} Array of anchors
   */
  static place(features, config, map = null) {
    const anchors = [];
    const spacing = config.spacing;
    const maxPerFeature = config.maxPerFeature;
    const minLength = config.minLength;
    const zoomAdaptive = config.zoomAdaptive || false;
    const partition = config.partition || 'union';

    if (!spacing) {
      throw new Error('LineSampleStrategy: spacing is required');
    }

    // Determine spacing in meters
    let spacingMeters;
    if (spacing.meters) {
      spacingMeters = spacing.meters;
    } else if (spacing.pixels && map) {
      const zoom = map.getZoom();
      const center = map.getCenter();
      const lat = center.lat;
      
      if (zoomAdaptive) {
        spacingMeters = GeometryUtils.pixelsToMeters(spacing.pixels, zoom, lat);
      } else {
        // Use center latitude for conversion
        spacingMeters = GeometryUtils.pixelsToMeters(spacing.pixels, zoom, lat);
      }
    } else {
      throw new Error('LineSampleStrategy: spacing must have meters or pixels (with map)');
    }

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('LineSampleStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        let lineCoords = [];

        switch (geometry.type) {
          case 'LineString':
            lineCoords = [geometry.coordinates];
            break;

          case 'MultiLineString':
            if (partition === 'per-part') {
              lineCoords = geometry.coordinates;
            } else {
              // Union: combine all lines into one
              lineCoords = [geometry.coordinates.flat()];
            }
            break;

          case 'Point':
            // Single point: place one anchor
            anchors.push({
              position: geometry.coordinates,
              featureId,
              props,
              weight: props.weight || 1
            });
            continue;

          case 'MultiPoint':
            // Multiple points: sample each
            for (const coord of geometry.coordinates) {
              anchors.push({
                position: coord,
                featureId,
                props,
                weight: props.weight || 1
              });
            }
            continue;

          default:
            Logger.warn(`LineSampleStrategy: unsupported geometry type '${geometry.type}'. Skipping feature id=${featureId}.`);
            continue;
        }

        // Sample each line
        for (const coords of lineCoords) {
          if (coords.length < 2) continue;

          // Calculate total length
          let totalLength = 0;
          const segmentLengths = [];
          for (let i = 0; i < coords.length - 1; i++) {
            const len = GeometryUtils.distanceMeters(coords[i], coords[i + 1]);
            segmentLengths.push(len);
            totalLength += len;
          }

          // Check minLength fallback
          if (minLength && totalLength < minLength) {
            // Fallback to centroid
            const centroid = GeometryUtils.centroidOfLine(coords);
            anchors.push({
              position: centroid,
              featureId,
              props,
              weight: props.weight || 1
            });
            continue;
          }

          // Sample along the line
          const samples = [];
          let distanceAlongLine = 0;
          let segmentIndex = 0;
          let segmentStartDistance = 0;

          // Always include first point
          samples.push(coords[0]);

          while (distanceAlongLine < totalLength) {
            distanceAlongLine += spacingMeters;

            if (distanceAlongLine >= totalLength) {
              // Include last point if we've reached the end
              if (samples.length === 0 || samples[samples.length - 1] !== coords[coords.length - 1]) {
                samples.push(coords[coords.length - 1]);
              }
              break;
            }

            // Find which segment contains this distance
            while (segmentIndex < segmentLengths.length &&
                   segmentStartDistance + segmentLengths[segmentIndex] < distanceAlongLine) {
              segmentStartDistance += segmentLengths[segmentIndex];
              segmentIndex++;
            }

            if (segmentIndex >= segmentLengths.length) break;

            // Interpolate point along segment
            const segmentProgress = (distanceAlongLine - segmentStartDistance) / segmentLengths[segmentIndex];
            const p1 = coords[segmentIndex];
            const p2 = coords[segmentIndex + 1];
            const interpolated = [
              p1[0] + (p2[0] - p1[0]) * segmentProgress,
              p1[1] + (p2[1] - p1[1]) * segmentProgress
            ];
            samples.push(interpolated);
          }

          // Apply maxPerFeature cap
          let finalSamples = samples;
          if (maxPerFeature && samples.length > maxPerFeature) {
            // Uniformly sample from the samples
            const step = samples.length / maxPerFeature;
            finalSamples = [];
            for (let i = 0; i < maxPerFeature; i++) {
              const idx = Math.floor(i * step);
              finalSamples.push(samples[idx]);
            }
          }

          // Create anchors
          for (const position of finalSamples) {
            anchors.push({
              position,
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        }
      } catch (error) {
        Logger.warn(`LineSampleStrategy: error processing feature id=${featureId}, skipping:`, error);
      }
    }

    return anchors;
  }
}

/**
 * GridGeoStrategy.js
 * Samples polygon interior at geodesic spacing (meters)
 */


class GridGeoStrategy {
  /**
   * Place anchors by sampling polygon interior at geodesic spacing
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config
   * @param {Object} map - MapLibre map instance (optional, for view-dependent operations)
   * @returns {Array} Array of anchors
   */
  static place(features, config, map = null) {
    const anchors = [];
    const spacing = config.spacing;
    const maxPerFeature = config.maxPerFeature;
    const minArea = config.minArea;
    const partition = config.partition || 'union';

    if (!spacing || !spacing.meters) {
      throw new Error('GridGeoStrategy: spacing with meters is required');
    }

    const spacingMeters = spacing.meters;

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('GridGeoStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        let polygons = [];

        switch (geometry.type) {
          case 'Polygon':
            polygons = [geometry.coordinates];
            break;

          case 'MultiPolygon':
            if (partition === 'per-part') {
              polygons = geometry.coordinates;
            } else {
              // Union: treat as single polygon (use first, others as holes)
              // For simplicity, process each polygon separately and combine
              polygons = geometry.coordinates;
            }
            break;

            default:
            Logger.warn(`GridGeoStrategy: unsupported geometry type '${geometry.type}'. Skipping feature id=${featureId}.`);
            continue;
        }

        // Process each polygon
        for (const polygon of polygons) {
          const exteriorRing = polygon[0];
          const holes = polygon.slice(1);

          // Check minArea fallback
          if (minArea) {
            const bbox = GeometryUtils.getBoundingBox(exteriorRing);
            const widthMeters = GeometryUtils.distanceMeters(
              [bbox.minLng, bbox.minLat],
              [bbox.maxLng, bbox.minLat]
            );
            const heightMeters = GeometryUtils.distanceMeters(
              [bbox.minLng, bbox.minLat],
              [bbox.minLng, bbox.maxLat]
            );
            const areaMeters2 = widthMeters * heightMeters; // Approximate

            if (areaMeters2 < minArea) {
              // Fallback to centroid
              const centroid = GeometryUtils.centroidOfPolygon(exteriorRing);
              anchors.push({
                position: centroid,
                featureId,
                props,
                weight: props.weight || 1
              });
              continue;
            }
          }

          // Get bounding box
          const bbox = GeometryUtils.getBoundingBox(exteriorRing);
          const centerLat = (bbox.minLat + bbox.maxLat) / 2;

          // Generate grid points
          const gridPoints = GeometryUtils.generateGeodesicGrid(bbox, spacingMeters, centerLat);

          // Filter points that are inside polygon (and not in holes)
          const interiorPoints = gridPoints.filter(point =>
            GeometryUtils.pointInPolygonWithHoles(point, exteriorRing, holes)
          );

          // Apply maxPerFeature cap
          let finalPoints = interiorPoints;
          if (maxPerFeature && interiorPoints.length > maxPerFeature) {
            // Uniformly sample
            const step = interiorPoints.length / maxPerFeature;
            finalPoints = [];
            for (let i = 0; i < maxPerFeature; i++) {
              const idx = Math.floor(i * step);
              finalPoints.push(interiorPoints[idx]);
            }
          }

          // Create anchors
          for (const position of finalPoints) {
            anchors.push({
              position,
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        }
      } catch (error) {
        Logger.warn(`GridGeoStrategy: error processing feature id=${featureId}, skipping:`, error);
        // Fallback to centroid on error
        try {
          if (geometry.type === 'Polygon') {
            const centroid = GeometryUtils.centroidOfPolygon(geometry.coordinates[0]);
            anchors.push({
              position: centroid,
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        } catch (fallbackError) {
          // Ignore fallback errors
        }
      }
    }

    return anchors;
  }
}

/**
 * GridScreenStrategy.js
 * Samples polygon interior at screen-grid centers (pixels)
 */


class GridScreenStrategy {
  /**
   * Place anchors by selecting screen-grid centers inside polygons
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config
   * @param {Object} map - MapLibre map instance (required for screen-grid)
   * @returns {Array} Array of anchors
   */
  static place(features, config, map = null) {
    const anchors = [];
    const spacing = config.spacing;
    const maxPerFeature = config.maxPerFeature;
    const jitterPixels = config.jitterPixels || 0;
    const partition = config.partition || 'union';

    if (!spacing || !spacing.pixels) {
      throw new Error('GridScreenStrategy: spacing with pixels is required');
    }

    if (!map) {
      throw new Error('GridScreenStrategy: map instance is required for screen-grid strategy');
    }

    const spacingPixels = spacing.pixels;

    // Get viewport bounds
    const bounds = map.getBounds();
    const ne = bounds.getNorthEast();
    const sw = bounds.getSouthWest();
    
    // Get canvas dimensions
    const canvas = map.getCanvas();
    const width = canvas.width;
    const height = canvas.height;

    // Generate screen grid centers
    const gridCenters = [];
    for (let y = spacingPixels / 2; y < height; y += spacingPixels) {
      for (let x = spacingPixels / 2; x < width; x += spacingPixels) {
        // Convert screen coordinates to geographic
        const lngLat = map.unproject([x, y]);
        gridCenters.push({
          screen: [x, y],
          geo: [lngLat.lng, lngLat.lat]
        });
      }
    }

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('GridScreenStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        let polygons = [];

        switch (geometry.type) {
          case 'Polygon':
            polygons = [geometry.coordinates];
            break;

          case 'MultiPolygon':
            if (partition === 'per-part') {
              polygons = geometry.coordinates;
            } else {
              // Union: process each polygon separately
              polygons = geometry.coordinates;
            }
            break;

          default:
            Logger.warn(`GridScreenStrategy: unsupported geometry type '${geometry.type}'. Skipping feature id=${featureId}.`);
            continue;
        }

        // Process each polygon
        for (const polygon of polygons) {
          const exteriorRing = polygon[0];
          const holes = polygon.slice(1);

          // Filter grid centers that are inside polygon
          const interiorCenters = gridCenters.filter(gridCenter => {
            const [lng, lat] = gridCenter.geo;
            // Check if point is within viewport bounds (quick check)
            if (lng < sw.lng || lng > ne.lng || lat < sw.lat || lat > ne.lat) {
              return false;
            }
            // Check if inside polygon (and not in holes)
            return GeometryUtils.pointInPolygonWithHoles([lng, lat], exteriorRing, holes);
          });

          // Apply maxPerFeature cap
          let finalCenters = interiorCenters;
          if (maxPerFeature && interiorCenters.length > maxPerFeature) {
            // Uniformly sample
            const step = interiorCenters.length / maxPerFeature;
            finalCenters = [];
            for (let i = 0; i < maxPerFeature; i++) {
              const idx = Math.floor(i * step);
              finalCenters.push(interiorCenters[idx]);
            }
          }

          // Create anchors
          for (const gridCenter of finalCenters) {
            let [lng, lat] = gridCenter.geo;

            // Apply jitter if configured
            if (jitterPixels > 0) {
              const jitterX = (Math.random() - 0.5) * 2 * jitterPixels;
              const jitterY = (Math.random() - 0.5) * 2 * jitterPixels;
              const jitteredScreen = [
                gridCenter.screen[0] + jitterX,
                gridCenter.screen[1] + jitterY
              ];
              const jitteredGeo = map.unproject(jitteredScreen);
              lng = jitteredGeo.lng;
              lat = jitteredGeo.lat;
            }

            anchors.push({
              position: [lng, lat],
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        }
      } catch (error) {
        Logger.warn(`GridScreenStrategy: error processing feature id=${featureId}, skipping:`, error);
        // Fallback to centroid on error
        try {
          if (geometry.type === 'Polygon') {
            const centroid = GeometryUtils.centroidOfPolygon(geometry.coordinates[0]);
            anchors.push({
              position: centroid,
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        } catch (fallbackError) {
          // Ignore fallback errors
        }
      }
    }

    return anchors;
  }
}

/**
 * PolylabelStrategy.js
 * Better polygon label placement using pole of inaccessibility
 * Falls back to centroid if polylabel library is not available
 */


// Try to load polylabel library (optional dependency)
let polylabel = null;
try {
  // Try to import polylabel if available
  // Note: User needs to install 'polylabel' package separately
  // eslint-disable-next-line no-undef
  if (typeof require !== 'undefined') {
    try {
      const optionalRequire = require;
      polylabel = optionalRequire(['poly', 'label'].join(''));
    } catch (e) {
      // polylabel not available
    }
  }
} catch (e) {
  // polylabel not available
}

class PolylabelStrategy {
  /**
   * Place anchors using polylabel (pole of inaccessibility) for better label placement
   * Falls back to centroid if polylabel is not available
   * @param {Array} features - GeoJSON features
   * @param {Object} config - Placement config
   * @param {Object} map - MapLibre map instance (optional)
   * @returns {Array} Array of anchors
   */
  static place(features, config, map = null) {
    const anchors = [];
    const partition = config.partition || 'union';
    const precision = config.precision || 1.0; // Precision in meters for polylabel
    const timeout = config.timeout || 1000; // Timeout in ms

    // Check if polylabel is available
    const usePolylabel = polylabel !== null;

    if (!usePolylabel) {
      Logger.warn('PolylabelStrategy: polylabel library not available. Install with: npm install polylabel. Falling back to centroid.');
    }

    for (const feature of features) {
      if (!feature || !feature.geometry) {
        Logger.warn('PolylabelStrategy: skipping feature without geometry', feature);
        continue;
      }

      const geometry = feature.geometry;
      const featureId = feature.id || feature.properties?.id || null;
      const props = feature.properties || {};

      try {
        let positions = [];

        switch (geometry.type) {
          case 'Polygon':
            positions = [this._getPolylabelOrCentroid(geometry.coordinates, precision, timeout, usePolylabel, featureId)];
            break;

          case 'MultiPolygon':
            if (partition === 'per-part') {
              positions = geometry.coordinates.map(polygon =>
                this._getPolylabelOrCentroid(polygon, precision, timeout, usePolylabel, featureId)
              );
            } else {
              // Union: use polylabel of first polygon (or centroid)
              positions = [this._getPolylabelOrCentroid(geometry.coordinates[0], precision, timeout, usePolylabel, featureId)];
            }
            break;

          case 'LineString':
          case 'MultiLineString':
          case 'Point':
          case 'MultiPoint':
            // For non-polygon geometries, fallback to centroid
            if (geometry.type === 'LineString') {
              positions = [[GeometryUtils.centroidOfLine(geometry.coordinates)]];
            } else if (geometry.type === 'MultiLineString') {
              if (partition === 'per-part') {
                positions = geometry.coordinates.map(coords => [GeometryUtils.centroidOfLine(coords)]);
              } else {
                const allCoords = geometry.coordinates.flat();
                positions = [[GeometryUtils.centroidOfLine(allCoords)]];
              }
            } else if (geometry.type === 'Point') {
              positions = [geometry.coordinates];
            } else if (geometry.type === 'MultiPoint') {
              if (partition === 'per-part') {
                positions = geometry.coordinates.map(coord => coord);
              } else {
                positions = [[GeometryUtils.centroidOfPoints(geometry.coordinates)]];
              }
            }
            break;

          default:
          Logger.warn(`PolylabelStrategy: unsupported geometry type '${geometry.type}'. Skipping feature id=${featureId}.`);
            continue;
        }

        // Create anchors from positions
        for (const [lng, lat] of positions) {
          if (typeof lng === 'number' && typeof lat === 'number' && isFinite(lng) && isFinite(lat)) {
            anchors.push({
              position: [lng, lat],
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        }
      } catch (error) {
        Logger.warn(`PolylabelStrategy: error processing feature id=${featureId}, falling back to centroid:`, error);
        // Fallback to centroid
        try {
          if (geometry.type === 'Polygon') {
            const centroid = GeometryUtils.centroidOfPolygon(geometry.coordinates[0]);
            anchors.push({
              position: centroid,
              featureId,
              props,
              weight: props.weight || 1
            });
          }
        } catch (fallbackError) {
          // Ignore fallback errors
        }
      }
    }

    return anchors;
  }

  /**
   * Get polylabel or fallback to centroid
   * @private
   */
  static _getPolylabelOrCentroid(polygon, precision, timeout, usePolylabel, featureId) {
    if (!usePolylabel || !polylabel) {
      // Fallback to centroid
      return GeometryUtils.centroidOfPolygon(polygon[0]);
    }

    try {
      // Convert GeoJSON polygon format to polylabel format
      // polylabel expects: [[[lng, lat], ...], ...] where first ring is exterior, rest are holes
      const polygonFormat = polygon.map(ring => ring.map(coord => [coord[0], coord[1]]));

      // Run polylabel with timeout protection
      const startTime = Date.now();
      const result = polylabel(polygonFormat, precision);

      // Check timeout
      if (Date.now() - startTime > timeout) {
        Logger.warn(`PolylabelStrategy: timeout for feature id=${featureId}, falling back to centroid`);
        return GeometryUtils.centroidOfPolygon(polygon[0]);
      }

      // polylabel returns {x: lng, y: lat}
      return [result.x, result.y];
    } catch (error) {
      Logger.warn(`PolylabelStrategy: error computing polylabel for feature id=${featureId}, falling back to centroid:`, error);
      return GeometryUtils.centroidOfPolygon(polygon[0]);
    }
  }
}

/**
 * Placement Strategy Registry
 * Central registry for all placement strategies
 */


const STRATEGIES = {
  'point': PointStrategy,
  'centroid': CentroidStrategy,
  'line-sample': LineSampleStrategy,
  'grid-geo': GridGeoStrategy,
  'grid-screen': GridScreenStrategy,
  'polylabel': PolylabelStrategy, // Optional: requires 'polylabel' package
};

class PlacementStrategyRegistry {
  /**
   * Register a placement strategy
   * @param {string} name - Strategy name
   * @param {Object} strategy - Strategy object with `place` method
   */
  static register(name, strategy) {
    if (typeof strategy.place !== 'function') {
      throw new Error(`PlacementStrategyRegistry: strategy '${name}' must have a 'place' method`);
    }
    STRATEGIES[name] = strategy;
  }

  /**
   * Get a placement strategy
   * @param {string} name - Strategy name
   * @returns {Object|null} Strategy object or null if not found
   */
  static get(name) {
    return STRATEGIES[name] || null;
  }

  /**
   * Check if a strategy exists
   * @param {string} name - Strategy name
   * @returns {boolean}
   */
  static has(name) {
    return name in STRATEGIES;
  }

  /**
   * List all registered strategy names
   * @returns {Array<string>}
   */
  static list() {
    return Object.keys(STRATEGIES);
  }
}

/**
 * PlacementEngine.js
 * Main engine that converts GeoJSON source to anchor points using placement strategies
 */


class PlacementEngine {
  /**
   * Convert GeoJSON source to anchor points
   * @param {Object} source - GeoJSON FeatureCollection, Feature, or array of Features
   * @param {Object} placementConfig - Placement configuration
   * @param {Object} map - MapLibre map instance (required for view-dependent strategies)
   * @returns {Array} Array of anchors: { position: [lng, lat], featureId, props, weight? }
   */
  static place(source, placementConfig, map = null) {
    // Normalize source to array of features
    const features = PlacementValidator.normalizeSource(source);

    if (features.length === 0) {
      return [];
    }

    // Get strategy
    const strategyName = placementConfig.strategy;
    const strategy = PlacementStrategyRegistry.get(strategyName);

    if (!strategy) {
      throw new Error(`PlacementEngine: strategy '${strategyName}' not found. Available: ${PlacementStrategyRegistry.list().join(', ')}`);
    }

    // Merge with defaults
    const defaults = PlacementValidator.getDefaultPlacementConfig(strategyName);
    const config = {
      ...defaults,
      ...placementConfig
    };

    // Check if strategy needs map (for view-dependent operations)
    const needsMap = strategyName === 'grid-screen' || 
                     (strategyName === 'line-sample' && (config.spacing?.pixels || config.zoomAdaptive));

    if (needsMap && !map) {
      if (strategyName === 'grid-screen') {
        throw new Error('PlacementEngine: strategy \'grid-screen\' requires map instance.');
      }
      Logger.warn(`PlacementEngine: strategy '${strategyName}' with pixel spacing or zoomAdaptive requires map instance. Some features may be skipped.`);
    }

    // Apply jitter if configured
    const anchors = strategy.place(features, config, map);
    
    if (config.jitterPixels && config.jitterPixels > 0 && map) {
      return PlacementEngine._applyJitter(anchors, config.jitterPixels, map);
    }

    return anchors;
  }

  /**
   * Apply jitter to anchors to avoid exact overlaps
   * @private
   */
  static _applyJitter(anchors, jitterPixels, map) {
    return anchors.map(anchor => {
      const [lng, lat] = anchor.position;
      
      // Project to screen, add jitter, unproject back
      const screenPoint = map.project([lng, lat]);
      const jitterX = (Math.random() - 0.5) * 2 * jitterPixels;
      const jitterY = (Math.random() - 0.5) * 2 * jitterPixels;
      
      const jitteredScreen = [screenPoint.x + jitterX, screenPoint.y + jitterY];
      const jitteredGeo = map.unproject(jitteredScreen);

      return {
        ...anchor,
        position: [jitteredGeo.lng, jitteredGeo.lat]
      };
    });
  }

  /**
   * Check if placement needs recomputation on view change
   * @param {Object} placementConfig - Placement configuration
   * @returns {boolean}
   */
  static needsViewUpdate(placementConfig) {
    if (!placementConfig) return false;

    const strategy = placementConfig.strategy;
    const hasPixelSpacing = placementConfig.spacing?.pixels;
    const zoomAdaptive = placementConfig.zoomAdaptive;

    // grid-screen is always view-dependent
    if (strategy === 'grid-screen') {
      return true;
    }

    // Other strategies are view-dependent if using pixel spacing or zoomAdaptive
    return hasPixelSpacing || zoomAdaptive;
  }
}

/**
 * PlacementController.js
 * Owns geometry placement cache, anchor normalization, and anchor hit testing.
 */


class PlacementController {
  constructor() {
    this.anchors = [];
    this.cacheKey = null;
    this.lastViewState = null;
    this.maxWeight = 1;
  }

  reset() {
    this.anchors = [];
    this.cacheKey = null;
    this.lastViewState = null;
    this.maxWeight = 1;
  }

  clearCache() {
    this.cacheKey = null;
  }

  hasPlacement(config) {
    return Boolean(config?.source && config?.placement);
  }

  needsViewUpdate(config) {
    return PlacementEngine.needsViewUpdate(config?.placement);
  }

  update(config, map, canvasManager) {
    if (!this.hasPlacement(config)) {
      this.anchors = [];
      return this.anchors;
    }

    const needsViewUpdate = this.needsViewUpdate(config);
    const viewState = this._getViewState(map, canvasManager);
    const cacheKey = this._getCacheKey(config.placement, needsViewUpdate, viewState);

    if (this._canUseCache(cacheKey, needsViewUpdate, viewState, map)) {
      return this.anchors;
    }

    try {
      this.anchors = PlacementEngine.place(config.source, config.placement, map);
      this.cacheKey = cacheKey;
      this.lastViewState = viewState;
      this.maxWeight = this.anchors.length > 0
        ? Math.max(...this.anchors.map((anchor) => anchor.weight || 1), 1)
        : 1;

      Logger.log(`[PlacementController] Placement computed: ${this.anchors.length} anchors`);
    } catch (error) {
      Logger.error('[PlacementController] Placement error:', error);
      this.reset();
    }

    return this.anchors;
  }

  getAnchorAt(point, config, map) {
    if (!map || this.anchors.length === 0) {
      return null;
    }

    const { x, y } = point;
    const anchorSize = config.anchorSizePixels ||
      Math.round(config.cellSizePixels * config.glyphSize * 0.9);
    const hitRadius = anchorSize / 2 + 5;

    let nearestAnchor = null;
    let minDistance = Infinity;

    for (const anchor of this.anchors) {
      try {
        const screenPoint = map.project(anchor.position);
        const distance = Math.sqrt(
          Math.pow(x - screenPoint.x, 2) + Math.pow(y - screenPoint.y, 2)
        );

        if (distance < hitRadius && distance < minDistance) {
          minDistance = distance;
          nearestAnchor = anchor;
        }
      } catch (error) {
        // Skip invalid anchors.
      }
    }

    if (!nearestAnchor) {
      return null;
    }

    const weight = nearestAnchor.weight || 1;
    const normalizedValue = weight / this.maxWeight;
    const screenPoint = map.project(nearestAnchor.position);

    return {
      mode: 'feature-anchors',
      anchor: nearestAnchor,
      featureId: nearestAnchor.featureId,
      props: nearestAnchor.props,
      weight,
      normalizedValue,
      cellData: [{ data: nearestAnchor.props, weight }],
      x: screenPoint.x,
      y: screenPoint.y,
    };
  }

  _getViewState(map, canvasManager) {
    if (!map) return null;

    const displaySize = canvasManager.getDisplaySize();
    return {
      zoom: Math.floor(map.getZoom() * 10) / 10,
      center: map.getCenter(),
      width: displaySize.width,
      height: displaySize.height,
    };
  }

  _getCacheKey(placement, needsViewUpdate, viewState) {
    const baseKey = `${placement.strategy}-${JSON.stringify(placement)}`;
    return needsViewUpdate && viewState
      ? `${baseKey}-${JSON.stringify(viewState)}`
      : baseKey;
  }

  _canUseCache(cacheKey, needsViewUpdate, viewState, map) {
    if (this.cacheKey !== cacheKey || this.anchors.length === 0) {
      return false;
    }

    if (!needsViewUpdate || !viewState || !this.lastViewState) {
      return true;
    }

    const zoomDelta = Math.abs(viewState.zoom - this.lastViewState.zoom);
    const panDeltaX = Math.abs(viewState.center.lng - this.lastViewState.center.lng);
    const panDeltaY = Math.abs(viewState.center.lat - this.lastViewState.center.lat);
    const bounds = map.getBounds();
    const viewportWidthDegrees = bounds.getEast() - bounds.getWest();
    const viewportHeightDegrees = bounds.getNorth() - bounds.getSouth();
    const panThresholdFraction = 0.25;

    return zoomDelta <= 0.5 &&
      panDeltaX <= viewportWidthDegrees * panThresholdFraction &&
      panDeltaY <= viewportHeightDegrees * panThresholdFraction;
  }
}

/**
 * ScreenGridLayerGL.js
 * Main orchestrator class - composes all modular components
 */


class ScreenGridLayerGL {
  /**
   * Create a new ScreenGrid layer
   * @param {Object} options - Configuration options
   */
  constructor(options = {}) {
    // Configuration
    this.config = ConfigManager.create(options);

    // Components
    this.aggregator = new Aggregator();
    this.cellQueryEngine = new CellQueryEngine();
    this.canvasManager = new CanvasManager();
    this.renderer = new Renderer();
    this.eventBinder = new EventBinder();
    this.glyphController = new GlyphController(this);
    this.aggregationController = new AggregationController();
    this.placementController = new PlacementController();

    // Internal state
    this.map = null;
    this.gl = null;
    this.gridData = null;
    this._hoveredIndex = -1; // Track currently hovered cell index
  }

  // ============ MapLibre GL Interface ============

  get id() {
    return this.config.id;
  }

  get type() {
    return 'custom';
  }

  get renderingMode() {
    return '2d';
  }

  // ============ Preset Factories ============

  /**
   * Create a standard rectangular density grid.
   * @param {Object} options - ScreenGridLayerGL options
   * @returns {ScreenGridLayerGL}
   */
  static density(options = {}) {
    return new ScreenGridLayerGL({
      aggregationMode: 'screen-grid',
      renderMode: 'screen-grid',
      ...options,
    });
  }

  /**
   * Create a hexagonal screen-space density grid.
   * @param {Object} options - ScreenGridLayerGL options
   * @returns {ScreenGridLayerGL}
   */
  static hexDensity(options = {}) {
    return new ScreenGridLayerGL({
      aggregationMode: 'screen-hex',
      renderMode: 'screen-grid',
      ...options,
    });
  }

  /**
   * Create a gridded glyph map for point data.
   * @param {Object} options - ScreenGridLayerGL options
   * @returns {ScreenGridLayerGL}
   */
  static glyphMap(options = {}) {
    return new ScreenGridLayerGL({
      aggregationMode: 'screen-grid',
      renderMode: 'screen-grid',
      enableGlyphs: true,
      ...options,
    });
  }

  /**
   * Create feature-anchored glyphs from GeoJSON source + placement.
   * @param {Object} options - ScreenGridLayerGL options
   * @returns {ScreenGridLayerGL}
   */
  static featureGlyphs(options = {}) {
    return new ScreenGridLayerGL({
      renderMode: 'feature-anchors',
      enableGlyphs: true,
      ...options,
    });
  }

  // ============ Lifecycle Hooks ============

  /**
   * Called when layer is added to map
   */
  onAdd(map, gl) {
    this.map = map;
    this.gl = gl;

    try {
      // Initialize canvas
      this.canvasManager.init(map);

      // Initialize aggregation mode
      this.aggregationController.init(this.config, this.map);

      // Initialize glyph plugin for this layer (if configured)
      this.glyphController.init(this.config);

      // Bind events
      this.eventBinder.bind(map, {
        handleHover: (e) => this._handleHover(e),
        handleClick: (e) => this._handleClick(e),
        handleZoom: () => this._handleZoom(),
        handleMove: () => this._handleMove(),
      });

      // Project initial data
      this._updatePlacement();

      Logger.log('ScreenGridLayerGL added to map');
    } catch (error) {
      Logger.error('Error adding ScreenGridLayerGL to map:', error);
    }
  }

  /**
   * Called before each render
   */
  prerender() {
    this._updatePlacement();
  }

  /**
   * Called when layer is removed from map
   */
  onRemove() {
    this.eventBinder.unbind();
    this.canvasManager.cleanup();
    this.aggregationController.destroy();
    this.glyphController.destroy(this.config);

    this.map = null;
    this.gridData = null;
    this.placementController.reset();

    Logger.log('ScreenGridLayerGL removed from map');
  }

  /**
   * Called to render the layer
   */
  render() {
    const ctx = this.canvasManager.getContext();
    if (!ctx) {
      return;
    }

    // If disabled, clear the canvas and return
    if (!this.config.enabled) {
      this.canvasManager.clear();
      return;
    }

    this._aggregate();
    try {
      this._draw();
    } catch (e) {
      Logger.error('[ScreenGridLayerGL] Error in _draw():', e);
      throw e;
    }
  }

  // ============ Data & Config Management ============

  /**
   * Update data
   * @param {Array} newData - New data array
   */
  setData(newData) {
    this.config = ConfigManager.update(this.config, { data: newData });
    this._updatePlacement();
    
    // Trigger repaint so changes are visible immediately
    if (this.map) {
      this.map.triggerRepaint();
    }
  }

  /**
   * Update configuration
   * @param {Object} updates - Partial configuration updates
   */
  setConfig(updates) {
    const previousGlyph = this.config ? this.config.glyph : null;
    const previousAggregationMode = this.config ? this.config.aggregationMode : null;
    const previousSource = this.config ? this.config.source : null;
    const previousPlacement = this.config ? JSON.stringify(this.config.placement) : null;
    const previousRenderMode = this.config ? this.config.renderMode : null;
    
    this.config = ConfigManager.update(this.config, updates);

    // If glyph name changed, re-initialize/destroy plugin lifecycle
    const newGlyph = this.config ? this.config.glyph : null;
    if (previousGlyph !== newGlyph) {
      this.glyphController.destroy({ ...this.config, glyph: previousGlyph });
      this.glyphController.init(this.config);
    }

    // If aggregation mode changed, re-initialize mode
    const newAggregationMode = this.config ? this.config.aggregationMode : null;
    if (previousAggregationMode !== newAggregationMode) {
      this.aggregationController.destroy();
      this.aggregationController.init(this.config, this.map);
      // Clear grid data when mode changes
      this.gridData = null; // Clear stale aggregation data from previous mode
      // Clear canvas to remove old rendering from previous mode
      if (this.canvasManager) {
        this.canvasManager.clear();
      }
    }

    // If source or placement changed, clear placement cache
    const newSource = this.config ? this.config.source : null;
    const newPlacement = this.config ? JSON.stringify(this.config.placement) : null;
    if (previousSource !== newSource || previousPlacement !== newPlacement) {
      this.placementController.reset();
    }

    // If renderMode changed, clear grid data
    const newRenderMode = this.config ? this.config.renderMode : null;
    if (previousRenderMode !== newRenderMode) {
      this.gridData = null;
      if (this.canvasManager) {
        this.canvasManager.clear();
      }
    }

    this._updatePlacement();
    
    // Trigger repaint so changes are visible immediately
    if (this.map) {
      this.map.triggerRepaint();
    }
  }

  // ============ Public Query Methods ============

  /**
   * Get cell information at a point
   * @param {Object} point - {x, y}
   * @returns {Object|null} Cell information or anchor information
   */
  getCellAt(point) {
    // Feature-anchors mode: find nearest anchor
    if (this.config.renderMode === 'feature-anchors') {
      return this.placementController.getAnchorAt(point, this.config, this.map);
    }

    // Normal mode (screen-grid)
    if (!this.gridData || !this.aggregationController.modePlugin) {
      // Fallback to old behavior for backward compatibility
      return this.cellQueryEngine.getCellAt(point);
    }
    return this.aggregationController.getCellAt(point, this.gridData, this.map);
  }

  /**
   * Get cells in a rectangular region
   * @param {Object} bounds - {minX, minY, maxX, maxY}
   * @returns {Array} Cells in bounds
   */
  getCellsInBounds(bounds) {
    return this.cellQueryEngine.getCellsInBounds(bounds);
  }

  /**
   * Get grid statistics
   * @returns {Object} Grid statistics
   */
  getGridStats() {
    return this.aggregationController.getStats(this.gridData, this.aggregator);
  }

  // ============ Internal Methods ============

  /**
   * Refresh derived point data ahead of aggregation.
   * Only the source+placement path needs work here (anchor recomputation);
   * for plain data the aggregation modes project points themselves during
   * render, so projecting here would duplicate that work every frame.
   * @private
   */
  _updatePlacement() {
    if (!this.map) return;

    if (this.config.source && this.config.placement) {
      this.placementController.update(this.config, this.map, this.canvasManager);
    }
  }

  /**
   * Aggregate points into grid
   * Skips aggregation if renderMode is 'feature-anchors'
   * @private
   */
  _aggregate() {
    // Skip aggregation for feature-anchors mode
    if (this.config.renderMode === 'feature-anchors') {
      this.gridData = null;
      return;
    }

    if (!this.map) {
      return;
    }

    // Determine data source
    let dataToAggregate = this.config.data;
    let getPosition = this.config.getPosition;
    let getWeight = this.config.getWeight;

    // If using placement, convert anchors to data format
    if (this.config.source && this.config.placement) {
      dataToAggregate = this.placementController.anchors.map(anchor => ({
        position: anchor.position,
        weight: anchor.weight || 1,
        anchor: anchor
      }));
      getPosition = (d) => d.position;
      getWeight = (d) => d.weight;
    }

    const { width, height } = this.canvasManager.getDisplaySize();

    // Aggregate using mode plugin
    try {
      this.gridData = this.aggregationController.aggregate(
        dataToAggregate,
        getPosition,
        getWeight,
        this.map,
        this.config,
        { width, height }
      );
    } catch (e) {
      Logger.error('[ScreenGridLayerGL] Error during aggregation:', e);
      throw e;
    }

    // Update cell query engine (for screen-space modes)
    if (this.aggregationController.isScreenSpace()) {
      this.cellQueryEngine.setAggregationResult(this.gridData);
    }

    // Trigger callback
    if (this.config.onAggregate) {
      try {
        this.config.onAggregate(this.gridData);
      } catch (e) {
        Logger.error('[ScreenGridLayerGL] Error in onAggregate callback:', e);
        // Don't throw - allow rendering to continue even if callback fails
      }
    }
  }

  /**
   * Draw grid to canvas
   * Handles both screen-grid (aggregated) and feature-anchors (direct) rendering
   * @private
   */
  _draw() {
    const ctx = this.canvasManager.getContext();
    if (!ctx) {
      return;
    }

    // Feature-anchors rendering mode: draw glyphs directly at anchor positions
    if (this.config.renderMode === 'feature-anchors') {
      this._drawFeatureAnchors(ctx);
      return;
    }

    // Normal rendering path (screen-grid mode)
    if (!this.gridData) {
      return;
    }

    const onDrawCell = this.glyphController.getDrawCallback(this.config);

    // Prepare config for rendering
    const renderConfig = {
      colorScale: this.config.colorScale,
      enableGlyphs: this.config.enableGlyphs || Boolean(onDrawCell),
      onDrawCell: onDrawCell,
      glyphSize: this.config.glyphSize,
      showBackground: this.config.aggregationModeConfig?.showBackground, // Extract showBackground from mode config
      normalizationFunction: this.config.normalizationFunction, // Pass normalization function
      normalizationContext: this.config.normalizationContext, // Pass normalization context
      _hoveredIndex: this._hoveredIndex, // Pass tracked hover state
    };

    // Merge mode config (showBackground is already extracted above, so it won't conflict)
    const modeConfig = {
      ...renderConfig,
      ...this.config.aggregationModeConfig,
    };

    // Render using mode plugin
    try {
      this.aggregationController.render(this.gridData, ctx, modeConfig, this.map);
    } catch (e) {
      Logger.error('[ScreenGridLayerGL] Error in modePlugin.render():', e);
      throw e;
    }
  }

  /**
   * Handle hover event
   * @private
   */
  _handleHover(e) {
    // Only a glyph callback can render a cell differently when hovered; the base
    // colour path ignores hover state. So hover only needs to do work when a
    // glyph is active or an onHover callback is registered — otherwise every
    // mouse move would pointlessly query a cell and force a full canvas repaint
    // (expensive in hex mode, where each cell is a 6-vertex path).
    const wantsHoverRender = (this.config.enableGlyphs || Boolean(this.config.onDrawCell))
      && this.config.hoverRepaint !== false;
    const wantsHoverCallback = typeof this.config.onHover === 'function';
    if (!wantsHoverRender && !wantsHoverCallback) return;

    const cell = this.getCellAt({ x: e.point.x, y: e.point.y });
    const newHoveredIndex = (cell && cell.index !== undefined) ? cell.index : -1;

    if (this._hoveredIndex !== newHoveredIndex) {
      this._hoveredIndex = newHoveredIndex;
      // Repaint only when the rendered output depends on hover (glyph highlight).
      if (wantsHoverRender && this.map) {
        this.map.triggerRepaint();
      }
    }

    if (wantsHoverCallback) {
      this.config.onHover({ cell, event: e });
    }
  }

  /**
   * Handle click event
   * @private
   */
  _handleClick(e) {
    // Pass layer instance so it can use mode-aware getCellAt() for both grid and hex modes
    EventHandlers.handleClick(e, this, this.config.onClick);
  }

  /**
   * Handle zoom event
   * @private
   */
  _handleZoom() {
    // Check if placement needs view update
    if (this.config.source && this.config.placement) {
      const needsViewUpdate = this.placementController.needsViewUpdate(this.config);
      if (needsViewUpdate) {
        // Clear placement cache to force recomputation
        this.placementController.clearCache();
        this._updatePlacement();
        if (this.map) {
          this.map.triggerRepaint();
        }
        return;
      }
    }

    if (!this.aggregationController.needsUpdateOnZoom()) {
      return; // Mode doesn't need update on zoom
    }

    EventHandlers.handleZoom(this.map, this.config, () => {
      this._updatePlacement();
    });
  }

  /**
   * Handle move event
   * @private
   */
  _handleMove() {
    // Check if placement needs view update
    if (this.config.source && this.config.placement) {
      const needsViewUpdate = this.placementController.needsViewUpdate(this.config);
      if (needsViewUpdate) {
        // Clear placement cache to force recomputation
        this.placementController.clearCache();
        this._updatePlacement();
        if (this.map) {
          this.map.triggerRepaint();
        }
        return;
      }
    }

    if (!this.aggregationController.needsUpdateOnMove()) {
      return; // Mode doesn't need update on move
    }

    EventHandlers.handleMove(() => {
      this._updatePlacement();
    });
  }

  /**
   * Draw feature anchors directly (feature-anchors rendering mode)
   * @private
   */
  _drawFeatureAnchors(ctx) {
    const anchors = this.placementController.anchors;
    if (!this.map || anchors.length === 0) {
      Logger.log('[ScreenGridLayerGL] _drawFeatureAnchors: no anchors to draw');
      return;
    }

    // Clear canvas
    this.canvasManager.clear();

    const onDrawCell = this.glyphController.getDrawCallback(this.config);

    // If no glyph drawing, skip (or could draw simple circles)
    if (!onDrawCell && !this.config.enableGlyphs) {
      return;
    }

    // Get anchor size
    const anchorSize = this.config.anchorSizePixels || 
                      Math.round(this.config.cellSizePixels * this.config.glyphSize * 0.9);

    // Calculate max weight once (outside loop)
    const maxWeight = this.placementController.maxWeight;

    // Project anchors to screen space and draw
    for (const anchor of anchors) {
      try {
        const [lng, lat] = anchor.position;
        const screenPoint = this.map.project([lng, lat]);
        const x = screenPoint.x;
        const y = screenPoint.y;

        // Check if anchor is within viewport (with some margin)
        const { width, height } = this.canvasManager.getDisplaySize();
        if (x < -anchorSize || x > width + anchorSize ||
            y < -anchorSize || y > height + anchorSize) {
          continue; // Skip anchors outside viewport
        }

        // Normalize weight (simple normalization: use weight / maxWeight)
        // For feature-anchors, we might want to normalize across all anchors
        const weight = anchor.weight || 1;
        const normVal = weight / maxWeight;

        const cellInfo = {
          id: `feature-anchor:${anchor.featureId}`,
          spatial: {
            type: 'feature-anchor',
            aggregationMode: 'feature-anchors',
            centroid: { x, y },
            zoom: this.map.getZoom(),
            cellSizePixels: anchorSize,
            viewportDependent: false
          },
          records: {
            count: 1,
            denominator: 1,
            rawRefs: [{ data: anchor.props, weight }]
          },
          measures: { count: 1, weight, fields: {} },
          reliability: {
            sampleSize: 1,
            sampleSizeClass: 'low',
            missingFieldCount: 0,
            heterogeneousFieldCount: 0,
            warnings: ['single-feature-anchor']
          },
          comparability: {
            normalization: 'feature-weight',
            viewportDependent: false,
            validAcrossZoom: true,
            comparableAcrossCells: true,
            comparableAcrossViewports: true
          },
          cellData: [{ data: anchor.props, weight: weight }],
          glyphRadius: anchorSize / 2,
          cellSize: anchorSize,
          anchor: anchor,
          featureId: anchor.featureId,
          props: anchor.props
        };

        // Draw glyph
        if (onDrawCell) {
          onDrawCell(ctx, x, y, normVal, cellInfo);
        } else if (this.config.enableGlyphs) {
          // Fallback: draw simple circle
          const color = this.config.colorScale ? this.config.colorScale(normVal) : [255, 100, 200, 200];
          ctx.fillStyle = `rgba(${color[0]}, ${color[1]}, ${color[2]}, ${color[3] / 255})`;
          ctx.beginPath();
          ctx.arc(x, y, anchorSize / 2, 0, 2 * Math.PI);
          ctx.fill();
        }
      } catch (error) {
        Logger.warn(`[ScreenGridLayerGL] Error drawing anchor:`, error);
      }
    }
  }

  // ============ Static Glyph Utilities ============

  static drawCircleGlyph = GlyphUtilities.drawCircleGlyph;
  static drawBarGlyph = GlyphUtilities.drawBarGlyph;
  static drawPieGlyph = GlyphUtilities.drawPieGlyph;
  static drawScatterGlyph = GlyphUtilities.drawScatterGlyph;
  static drawDonutGlyph = GlyphUtilities.drawDonutGlyph;
  static drawHeatmapGlyph = GlyphUtilities.drawHeatmapGlyph;
  static drawRadialBarGlyph = GlyphUtilities.drawRadialBarGlyph;
  static drawTimeSeriesGlyph = GlyphUtilities.drawTimeSeriesGlyph;
}

/**
 * validateSpec.js
 * Validator for Screengrid grammar specifications.
 *
 * Two kinds of output:
 *  - errors:   the spec cannot be rendered or references incompatible fields
 *  - warnings: the spec renders but may mislead for the stated analytical intent
 *              (cartographic validation rules — executable design knowledge)
 *
 * Also reports `checkability`: 'full' for fully declarative specs, 'partial' when the
 * spec uses the custom-function escape hatch (design logic the validator cannot see).
 *
 * The JSON Schemas in ./schemas/ are the structural contracts; this validator adds the
 * cross-field and cartographic rules that JSON Schema cannot express.
 */

const SPEC_VERSION = '0.2.0';

const GLYPHS = new Set(['heatmap', 'circle', 'bar', 'pie', 'ring', 'custom']);
const AGGREGATIONS = new Set(['count', 'sum', 'mean', 'max', 'min', 'derived', 'custom']);
const NORMALIZATIONS = new Set(['max-local', 'max-global', 'z-score', 'percentile']);
const PALETTES = new Set(['ember', 'viridis', 'ocean', 'categorical', 'slate']);
const INTENTS = new Set(['density', 'composition', 'profile-comparison', 'temporal-trend', 'anomaly', 'uncertainty', 'flow-balance', 'suitability']);
const DERIVED_OPS = new Set(['weighted-sum', 'ratio', 'difference']);
const UNCERTAINTY_MARKS = new Set(['band', 'interval', 'whisker']);

function validateSpec(spec) {
  const errors = [];
  const warnings = [];
  let checkability = 'full';

  // Structural pre-flight. The cross-field and cartographic rules below
  // dereference these containers directly (spec.screengrid.coordinateFields.x,
  // spec.glyph.type, ...), so a partially-built spec must come back as
  // { valid: false, errors } rather than throwing a TypeError. Specs are often
  // assembled incrementally (LLM authoring, the demo's patch-validate loop), so
  // returning actionable errors here is part of the contract.
  const structuralErrors = preflightStructure(spec);
  if (structuralErrors.length > 0) {
    return { valid: false, errors: structuralErrors, warnings, checkability };
  }

  const fields = new Set(spec.datasetProfile?.fields?.map((field) => field.name) || []);
  const numeric = new Set((spec.datasetProfile?.fields || []).filter((field) => field.type === 'number').map((field) => field.name));
  const categoricalProfiles = (spec.datasetProfile?.fields || []).filter((field) => field.type === 'string');
  const parameters = new Map((spec.parameters || []).map((p) => [p.name, p]));
  const derivedMeasures = new Map((spec.screengrid?.derivedMeasures || []).map((m) => [m.name, m]));

  // --- Spec format version -------------------------------------------------
  if (!spec.version || typeof spec.version !== 'string') {
    errors.push('Spec is missing a "version" field; saved specs must declare the grammar version they conform to.');
  } else if (!/^\d+\.\d+(\.\d+)?$/.test(spec.version)) {
    errors.push(`Spec version "${spec.version}" is not a valid version string.`);
  } else if (spec.version.split('.')[0] !== SPEC_VERSION.split('.')[0]) {
    warnings.push(`Spec version ${spec.version} differs in major version from this validator (${SPEC_VERSION}); check the migration notes.`);
  }

  // --- Structural / reference checks ---------------------------------------
  if (!INTENTS.has(spec.intent?.task)) errors.push('Analytical intent is required and must be supported.');
  if (!fields.has(spec.screengrid.coordinateFields.x)) errors.push('X coordinate field is missing or unknown.');
  if (!fields.has(spec.screengrid.coordinateFields.y)) errors.push('Y coordinate field is missing or unknown.');
  if (!AGGREGATIONS.has(spec.screengrid.aggregation.function)) errors.push('Unsupported aggregation function.');
  if (!NORMALIZATIONS.has(spec.screengrid.normalization)) errors.push('Unsupported normalization.');
  if (spec.screengrid.cellSizePixels < 12 || spec.screengrid.cellSizePixels > 180) errors.push('Cell size must be between 12 and 180 pixels.');
  if (['sum', 'mean', 'max', 'min'].includes(spec.screengrid.aggregation.function) && !numeric.has(spec.screengrid.aggregation.field)) {
    errors.push('Numeric aggregation functions require a numeric aggregation field.');
  }
  if (!GLYPHS.has(spec.glyph.type)) errors.push('Unsupported glyph type.');
  if (!PALETTES.has(spec.glyph.palette)) errors.push('Unsupported palette.');

  validateParameters(spec, errors);
  validateDerivedMeasures(spec, fields, numeric, parameters, errors);

  // Aggregation function referencing derived / custom
  const aggregation = spec.screengrid.aggregation;
  if (aggregation.function === 'derived') {
    if (!aggregation.measure || !derivedMeasures.has(aggregation.measure)) {
      errors.push(`Derived aggregation references unknown measure "${aggregation.measure || ''}"; declare it in screengrid.derivedMeasures.`);
    }
  }
  if (aggregation.function === 'custom') {
    if (!aggregation.ref) {
      errors.push('Custom aggregation requires a "ref" naming a registered aggregation function.');
    }
    checkability = 'partial';
    warnings.push('This spec uses a custom aggregation function; its design logic is outside the grammar, so validation and reproducibility guarantees are partial.');
  }

  Object.entries(spec.glyph.channels || {}).forEach(([channel, config]) => {
    if (channel === 'measures') return;
    if (!config || config.field === null || config.field === 'count') return;
    if (!fields.has(config.field) && !derivedMeasures.has(config.field)) {
      errors.push(`${channel} channel references unknown field "${config.field}".`);
    }
  });
  (spec.glyph.channels?.measures || []).forEach((measure) => {
    if (derivedMeasures.has(measure.field)) return;
    if (!fields.has(measure.field)) errors.push(`Bar measure references unknown field "${measure.field}".`);
    else if (!numeric.has(measure.field)) errors.push(`Bar measure "${measure.field}" must be numeric.`);
  });

  const colorField = spec.glyph.channels?.color?.field;
  const colorProfile = spec.datasetProfile.fields.find((field) => field.name === colorField);
  if (colorProfile?.type === 'string' && spec.glyph.scales?.color !== 'categorical') {
    warnings.push('Categorical color fields should use a categorical color scale.');
  }
  if (spec.glyph.type === 'pie' && !spec.glyph.channels?.segments?.field) {
    warnings.push('Pie glyphs are most useful with a categorical segments field.');
  }

  validateSummaries(spec, fields, numeric, errors);
  validateCartography(spec, numeric, categoricalProfiles, derivedMeasures, warnings);
  validateTooltip(spec, fields, numeric, errors);
  validateCustomGlyph(spec, fields, numeric, errors, warnings);

  return { valid: errors.length === 0, errors, warnings, checkability };
}

function preflightStructure(spec) {
  if (!spec || typeof spec !== 'object') {
    return ['Spec must be an object.'];
  }
  const errors = [];
  const requireObject = (value, name) => {
    if (!value || typeof value !== 'object') {
      errors.push(`Spec is missing the "${name}" object.`);
      return false;
    }
    return true;
  };

  if (requireObject(spec.datasetProfile, 'datasetProfile') && !Array.isArray(spec.datasetProfile.fields)) {
    errors.push('datasetProfile.fields must be an array (use [] before profiling).');
  }
  requireObject(spec.intent, 'intent');
  if (requireObject(spec.screengrid, 'screengrid')) {
    requireObject(spec.screengrid.coordinateFields, 'screengrid.coordinateFields');
    requireObject(spec.screengrid.aggregation, 'screengrid.aggregation');
  }
  requireObject(spec.glyph, 'glyph');
  return errors;
}

function validateParameters(spec, errors) {
  const seen = new Set();
  (spec.parameters || []).forEach((param, index) => {
    const label = param.name || `#${index + 1}`;
    if (!param.name) errors.push(`Parameter ${label} is missing a name.`);
    if (param.name && seen.has(param.name)) errors.push(`Duplicate parameter name "${param.name}".`);
    seen.add(param.name);
    const domain = param.domain;
    if (!Array.isArray(domain) || domain.length !== 2 || !domain.every(Number.isFinite) || domain[0] >= domain[1]) {
      errors.push(`Parameter "${label}" needs a numeric domain [min, max] with min < max.`);
      return;
    }
    if (!Number.isFinite(param.default)) {
      errors.push(`Parameter "${label}" needs a numeric default.`);
    } else if (param.default < domain[0] || param.default > domain[1]) {
      errors.push(`Parameter "${label}" default ${param.default} is outside its domain [${domain[0]}, ${domain[1]}].`);
    }
  });
}

function validateDerivedMeasures(spec, fields, numeric, parameters, errors) {
  const seen = new Set();
  (spec.screengrid?.derivedMeasures || []).forEach((measure, index) => {
    const label = measure.name || `#${index + 1}`;
    if (!measure.name) errors.push(`Derived measure ${label} is missing a name.`);
    if (measure.name && seen.has(measure.name)) errors.push(`Duplicate derived measure name "${measure.name}".`);
    seen.add(measure.name);
    if (!DERIVED_OPS.has(measure.op)) {
      errors.push(`Derived measure "${label}" has unsupported op "${measure.op}".`);
      return;
    }

    const checkTerm = (term, context) => {
      if (!term || !term.field) {
        errors.push(`Derived measure "${label}" ${context} is missing a field.`);
        return;
      }
      if (!fields.has(term.field)) errors.push(`Derived measure "${label}" ${context} references unknown field "${term.field}".`);
      else if (!numeric.has(term.field)) errors.push(`Derived measure "${label}" ${context} field "${term.field}" must be numeric.`);
      if (term.weight && typeof term.weight === 'object') {
        if (!parameters.has(term.weight.param)) {
          errors.push(`Derived measure "${label}" ${context} weight references unknown parameter "${term.weight.param}".`);
        }
      }
    };

    if (measure.op === 'weighted-sum') {
      if (!Array.isArray(measure.terms) || measure.terms.length === 0) {
        errors.push(`Derived measure "${label}" (weighted-sum) requires at least one term.`);
      }
      (measure.terms || []).forEach((term, i) => checkTerm(term, `term ${i + 1}`));
    } else if (measure.op === 'difference') {
      if (!Array.isArray(measure.terms) || measure.terms.length !== 2) {
        errors.push(`Derived measure "${label}" (difference) requires exactly two terms.`);
      }
      (measure.terms || []).forEach((term, i) => checkTerm(term, `term ${i + 1}`));
    } else if (measure.op === 'ratio') {
      checkTerm(measure.numerator, 'numerator');
      const denominator = measure.denominator;
      if (!denominator || !denominator.type) {
        errors.push(`Derived measure "${label}" (ratio) requires an explicit denominator ({type: count|field|area|external}).`);
      } else if (denominator.type === 'field') {
        if (!denominator.field) errors.push(`Derived measure "${label}" denominator of type "field" needs a field.`);
        else if (!fields.has(denominator.field)) errors.push(`Derived measure "${label}" denominator references unknown field "${denominator.field}".`);
        else if (!numeric.has(denominator.field)) errors.push(`Derived measure "${label}" denominator field "${denominator.field}" must be numeric.`);
      } else if (denominator.type === 'external' && !Number.isFinite(denominator.value)) {
        errors.push(`Derived measure "${label}" denominator of type "external" needs a numeric value.`);
      }
    }
  });
}

function validateSummaries(spec, fields, numeric, errors) {
  (spec.screengrid?.summaries || []).forEach((summary) => {
    const label = summary.name || summary.op;
    if (summary.field && !fields.has(summary.field)) {
      errors.push(`Summary "${label}" references unknown field "${summary.field}".`);
    }
    const per = summary.per;
    if (per && per.type === 'field') {
      if (!per.field) errors.push(`Summary "${label}" denominator of type "field" needs a field.`);
      else if (!fields.has(per.field)) errors.push(`Summary "${label}" denominator references unknown field "${per.field}".`);
      else if (!numeric.has(per.field)) errors.push(`Summary "${label}" denominator field "${per.field}" must be numeric.`);
    }
    if (per && per.type === 'external' && !Number.isFinite(per.value)) {
      errors.push(`Summary "${label}" denominator of type "external" needs a numeric value.`);
    }
  });
}

function validateCartography(spec, numeric, categoricalProfiles, derivedMeasures, warnings) {
  if (spec.validation?.cartographicChecks === false) return;
  const task = spec.intent?.task;
  const comparison = spec.intent?.comparison;
  const maxCategories = spec.validation?.maxCategories || spec.glyph.limits?.maxCategories || 6;
  const minGlyphSize = spec.validation?.minGlyphSizePixels || spec.glyph.limits?.minSizePixels || 18;

  if (comparison && comparison !== 'within-cell' && spec.screengrid.normalization === 'max-local') {
    warnings.push('Local normalization supports pattern finding, but global normalization is safer for cross-cell or cross-view comparison claims.');
  }
  if (spec.screengrid.cellSizePixels * 0.82 < minGlyphSize && spec.glyph.type !== 'heatmap') {
    warnings.push(`Glyphs may be too small for reliable reading below ${minGlyphSize}px.`);
  }
  const segmentField = spec.glyph.channels?.segments?.field;
  const segmentProfile = categoricalProfiles.find((field) => field.name === segmentField);
  if (segmentProfile?.distinctCount > maxCategories && ['pie', 'ring', 'custom'].includes(spec.glyph.type)) {
    warnings.push(`The segment field has ${segmentProfile.distinctCount} categories; limit visible categories or aggregate long tails before using radial composition glyphs.`);
  }
  if (task === 'composition' && !segmentField) {
    warnings.push('Composition intent should include a categorical segment field or category-distribution summary.');
  }
  if (task === 'temporal-trend' && spec.glyph.type !== 'custom') {
    warnings.push('Temporal-trend intent is usually clearer with a custom line, point, or radial profile glyph.');
  }
  if ((task === 'uncertainty' || task === 'anomaly') && !specEncodesUncertainty(spec)) {
    warnings.push('This glyph does not explicitly encode uncertainty; add a band, interval, or whisker mark, bind the opacity channel to a reliability field, or use a glyph with uncertainty support.');
  }

  // Derived-measure comparability (the MCDA rules)
  const aggregation = spec.screengrid.aggregation;
  const activeDerived = aggregation.function === 'derived' ? derivedMeasures.get(aggregation.measure) : null;
  if (activeDerived && comparison && comparison !== 'within-cell' && spec.screengrid.normalization === 'max-local') {
    warnings.push(`Derived measure "${activeDerived.name}" is compared ${comparison} under local normalization; composite scores are only comparable across cells with global normalization.`);
  }
  if (activeDerived?.op === 'weighted-sum') {
    const unnormalized = (activeDerived.terms || []).filter((term) => (term.normalize || 'none') === 'none');
    if (unnormalized.length > 0 && (activeDerived.terms || []).length > 1) {
      warnings.push(`Derived measure "${activeDerived.name}" combines criteria without per-term normalization (${unnormalized.map((t) => t.field).join(', ')}); raw-unit criteria are not commensurable in a weighted sum.`);
    }
  }
  if (comparison === 'across-viewports') {
    const hasDenominator = (spec.screengrid.summaries || []).some((summary) => summary.per && summary.per.type !== 'none')
      || (spec.screengrid.derivedMeasures || []).some((measure) => measure.op === 'ratio');
    if (!hasDenominator) {
      warnings.push('Cross-viewport claims usually need an explicit denominator (a per/ratio definition); absolute screen-cell values change with the view.');
    }
  }

  const countSummary = (spec.screengrid.summaries || []).find((summary) => summary.op === 'count');
  if (!countSummary?.reliability?.warnBelowCount) {
    warnings.push('Add a low-count reliability threshold so sparse cells are not over-interpreted.');
  }
  const meanOnly = (spec.screengrid.summaries || []).some((summary) => summary.op === 'mean')
    && !(spec.screengrid.summaries || []).some((summary) => ['variance', 'missingness'].includes(summary.op));
  if (meanOnly && numeric.size > 0) {
    warnings.push('Mean summaries should be paired with variance or missingness checks to expose within-cell heterogeneity.');
  }
  if (['screen-grid', 'screen-hex'].includes(spec.screengrid.aggregationMode)) {
    warnings.push('Screen-space cells are viewport dependent; avoid presenting them as stable geographic districts.');
  }
}

function specEncodesUncertainty(spec) {
  if (spec.glyph.limits?.supportsUncertainty) return true;
  if (spec.glyph.channels?.opacity?.field && spec.glyph.channels.opacity.field !== 'count') return true;
  const marks = spec.glyph.custom?.marks || [];
  return marks.some((mark) => UNCERTAINTY_MARKS.has(mark.mark));
}

function validateTooltip(spec, fields, numeric, errors) {
  const tooltip = spec.interaction?.tooltip;
  if (!tooltip) return;
  if (tooltip.trigger && !['hover', 'click'].includes(tooltip.trigger)) errors.push('Tooltip trigger must be hover or click.');
  (tooltip.fields || []).forEach((field) => {
    if (!fields.has(field)) errors.push(`Tooltip field "${field}" is unknown.`);
  });
  (tooltip.calculations || []).forEach((calculation) => {
    if (calculation.field && !fields.has(calculation.field)) errors.push(`Tooltip calculation field "${calculation.field}" is unknown.`);
    if (calculation.field && !numeric.has(calculation.field) && !['mode', 'distinct'].includes(calculation.op)) {
      errors.push(`Tooltip calculation field "${calculation.field}" must be numeric for ${calculation.op}.`);
    }
  });
}

function validateCustomGlyph(spec, fields, numeric, errors, warnings) {
  if (spec.glyph.type !== 'custom') return;
  const custom = spec.glyph.custom;
  if (!custom || typeof custom !== 'object') {
    errors.push('Custom glyph requires a custom grammar object.');
    return;
  }
  if (!['cartesian-mini', 'radial'].includes(custom.layout)) errors.push('Custom glyph layout must be cartesian-mini or radial.');
  if (!Array.isArray(custom.marks) || custom.marks.length === 0) errors.push('Custom glyph requires at least one mark.');
  (custom.marks || []).forEach((mark, index) => {
    if (!['line', 'point', 'wedge', 'ring', 'band', 'interval', 'whisker'].includes(mark.mark)) {
      errors.push(`Custom mark ${index + 1} has an unsupported mark type.`);
    }
    const dataFields = mark.data?.fields || [];
    dataFields.forEach((field) => {
      if (!fields.has(field)) errors.push(`Custom mark references unknown field "${field}".`);
      else if (!numeric.has(field)) errors.push(`Custom mark field "${field}" must be numeric.`);
    });
    if (UNCERTAINTY_MARKS.has(mark.mark)) {
      ['lower', 'upper'].forEach((bound) => {
        const boundField = mark.data?.[bound];
        if (!boundField) {
          errors.push(`Custom ${mark.mark} mark ${index + 1} requires data.${bound}.`);
        } else if (!fields.has(boundField)) {
          errors.push(`Custom ${mark.mark} mark references unknown ${bound} field "${boundField}".`);
        } else if (!numeric.has(boundField)) {
          errors.push(`Custom ${mark.mark} mark ${bound} field "${boundField}" must be numeric.`);
        }
      });
      const centerField = mark.data?.field;
      if (centerField && !fields.has(centerField)) {
        errors.push(`Custom ${mark.mark} mark references unknown field "${centerField}".`);
      }
    }
  });
  if (custom.layout === 'radial' && !(custom.marks || []).some((mark) => mark.mark === 'wedge')) {
    warnings.push('Radial custom glyphs usually need a wedge mark.');
  }
}

function validateAssistantProposal(proposal) {
  const errors = [];
  if (!proposal || typeof proposal !== 'object') errors.push('Proposal must be an object.');
  if (!proposal.summary) errors.push('Proposal summary is required.');
  if (!Array.isArray(proposal.actions)) errors.push('Proposal actions must be an array.');

  (proposal.actions || []).forEach((action, index) => {
    if (!action.id) errors.push(`Action ${index + 1} is missing an id.`);
    if (!Array.isArray(action.patch)) errors.push(`Action ${index + 1} patch must be an array.`);
    (action.patch || []).forEach((operation) => {
      if (!['add', 'replace', 'remove'].includes(operation.op)) errors.push(`Unsupported patch op "${operation.op}".`);
      if (!operation.path?.startsWith('/')) errors.push('Patch paths must use JSON Pointer format.');
    });
  });

  return { valid: errors.length === 0, errors };
}

/**
 * compileSpec.js
 * Compiles a declarative Screengrid spec into executable pieces for ScreenGridLayerGL.
 *
 * This is the bridge between the grammar and the (deliberately generic) library:
 * derived measures and parameters are compiled into an ordinary aggregation function
 * and passed through the library's existing hooks — the library itself stays
 * domain-agnostic. Cell records have the shape pushed by Aggregator:
 * { data, weight, projectedX, projectedY }.
 */

/**
 * Resolve parameter values: declared defaults overlaid with runtime overrides,
 * clamped to each parameter's domain.
 * @param {Object} spec - Screengrid spec
 * @param {Object} overrides - {paramName: value} runtime values (e.g. from sliders)
 * @returns {Object} {paramName: number}
 */
function resolveParameters(spec, overrides = {}) {
  const values = {};
  (spec.parameters || []).forEach((param) => {
    let value = Object.prototype.hasOwnProperty.call(overrides, param.name)
      ? Number(overrides[param.name])
      : param.default;
    if (!Number.isFinite(value)) value = param.default;
    const [min, max] = param.domain || [-Infinity, Infinity];
    values[param.name] = Math.min(max, Math.max(min, value));
  });
  return values;
}

/**
 * Compile a derived measure into an aggregation function usable as
 * ScreenGridLayerGL's `aggregationFunction` (records => number).
 * @param {Object} spec - Screengrid spec (needed for datasetProfile stats and parameters)
 * @param {string} measureName - name of an entry in screengrid.derivedMeasures
 * @param {Object} parameterOverrides - runtime parameter values
 * @returns {Function} (records) => number
 */
function compileDerivedMeasure(spec, measureName, parameterOverrides = {}) {
  const measure = (spec.screengrid?.derivedMeasures || []).find((m) => m.name === measureName);
  if (!measure) throw new Error(`Unknown derived measure "${measureName}".`);
  const params = resolveParameters(spec, parameterOverrides);
  const fieldStats = new Map((spec.datasetProfile?.fields || []).map((f) => [f.name, f]));

  const termWeight = (term) => {
    if (term.weight === undefined || term.weight === null) return 1;
    if (typeof term.weight === 'number') return term.weight;
    const value = params[term.weight.param];
    if (!Number.isFinite(value)) throw new Error(`Weight parameter "${term.weight.param}" has no value.`);
    return value;
  };

  // Global term normalization uses the dataset profile's field range, so a record's
  // contribution is stable regardless of the current viewport (commensurable criteria).
  const termValue = (term, record) => {
    const raw = Number(record?.data?.[term.field]);
    if (!Number.isFinite(raw)) return null;
    let value = raw;
    if ((term.normalize || 'none') === 'global') {
      const stats = fieldStats.get(term.field);
      const min = Number(stats?.min);
      const max = Number(stats?.max);
      value = Number.isFinite(min) && Number.isFinite(max) && max > min ? (raw - min) / (max - min) : 0;
    }
    if (term.invert) value = 1 - value;
    return value;
  };

  const aggregate = measure.aggregate === 'sum' ? 'sum' : 'mean';

  if (measure.op === 'weighted-sum' || measure.op === 'difference') {
    const terms = measure.terms || [];
    const signs = measure.op === 'difference' ? [1, -1] : terms.map(() => 1);
    return function derivedAggregation(records) {
      let total = 0;
      let counted = 0;
      for (const record of records) {
        let score = 0;
        let valid = true;
        for (let t = 0; t < terms.length; t++) {
          const value = termValue(terms[t], record);
          if (value === null) { valid = false; break; }
          score += signs[t] * termWeight(terms[t]) * value;
        }
        if (!valid) continue;
        total += score;
        counted += 1;
      }
      if (counted === 0) return 0;
      return aggregate === 'sum' ? total : total / counted;
    };
  }

  if (measure.op === 'ratio') {
    const numerator = measure.numerator;
    const denominator = measure.denominator || { type: 'count' };
    return function ratioAggregation(records) {
      let top = 0;
      for (const record of records) {
        const value = termValue(numerator, record);
        if (value !== null) top += termWeight(numerator) * value;
      }
      let bottom = 0;
      if (denominator.type === 'count') {
        bottom = records.length;
      } else if (denominator.type === 'field') {
        for (const record of records) {
          const value = Number(record?.data?.[denominator.field]);
          if (Number.isFinite(value)) bottom += value;
        }
      } else if (denominator.type === 'external') {
        bottom = denominator.value;
      } else if (denominator.type === 'area') {
        // Screen-space cell area is constant per aggregation; the renderer's
        // normalization handles scale, so per-area reduces to the raw sum here.
        bottom = 1;
      }
      return bottom > 0 ? top / bottom : 0;
    };
  }

  throw new Error(`Unsupported derived measure op "${measure.op}".`);
}

/**
 * Compile a spec into ScreenGridLayerGL constructor options (data not included).
 * @param {Object} spec - Screengrid spec
 * @param {Object} options
 * @param {Object} options.parameters - runtime parameter overrides
 * @param {Object} options.customFunctions - {ref: fn} implementations for
 *   aggregation.function === 'custom' escape-hatch specs
 * @returns {Object} {layerOptions, parameters, checkability}
 */
function compileSpec(spec, { parameters = {}, customFunctions = {} } = {}) {
  const resolved = resolveParameters(spec, parameters);
  const aggregation = spec.screengrid.aggregation;
  let aggregationFunction;
  let checkability = 'full';

  if (aggregation.function === 'derived') {
    aggregationFunction = compileDerivedMeasure(spec, aggregation.measure, parameters);
  } else if (aggregation.function === 'custom') {
    checkability = 'partial';
    aggregationFunction = customFunctions[aggregation.ref];
    if (typeof aggregationFunction !== 'function') {
      throw new Error(`Custom aggregation "${aggregation.ref}" was not supplied in options.customFunctions.`);
    }
  } else if (aggregation.function === 'count') {
    aggregationFunction = 'count';
  } else {
    // Numeric builtins operate on a field of the original datum; adapt weight-based
    // builtins by mapping the field into the record weight the library aggregates.
    const field = aggregation.field;
    const builtin = aggregation.function;
    aggregationFunction = function fieldAggregation(records) {
      const values = [];
      for (const record of records) {
        const value = Number(record?.data?.[field]);
        if (Number.isFinite(value)) values.push(value);
      }
      if (values.length === 0) return 0;
      if (builtin === 'sum') return values.reduce((a, b) => a + b, 0);
      if (builtin === 'mean') return values.reduce((a, b) => a + b, 0) / values.length;
      if (builtin === 'max') return values.reduce((a, b) => (b > a ? b : a), -Infinity);
      if (builtin === 'min') return values.reduce((a, b) => (b < a ? b : a), Infinity);
      return 0;
    };
  }

  const { x, y } = spec.screengrid.coordinateFields;
  const layerOptions = {
    aggregationMode: spec.screengrid.aggregationMode,
    cellSizePixels: spec.screengrid.cellSizePixels,
    normalizationFunction: spec.screengrid.normalization,
    aggregationFunction,
    getPosition: (d) => [Number(d[x]), Number(d[y])],
    getWeight: () => 1,
  };

  return { layerOptions, parameters: resolved, checkability };
}

/**
 * DataUtilities.js
 * Minimal utility functions for extracting and processing cellData
 * These are pure functions that help with common patterns mentioned in the design docs
 */

/**
 * Extract and aggregate values by a key from cellData
 * Useful for category breakdowns (pie charts, bar charts)
 * @param {Array} cellData - Array of {data, weight, ...}
 * @param {Function|string} keyExtractor - Function to extract key from data, or property name
 * @param {Function|string} valueExtractor - Function to extract value from data, or property name (default: weight)
 * @param {Function} aggregator - Aggregation function (default: sum)
 * @returns {Map} Map of key -> aggregated value
 */
function groupBy(cellData, keyExtractor, valueExtractor = null, aggregator = null) {
  if (!cellData || cellData.length === 0) return new Map();

  const getKey = typeof keyExtractor === 'string' 
    ? (item) => item.data[keyExtractor]
    : keyExtractor;

  const getValue = valueExtractor === null
    ? (item) => item.weight || 0
    : typeof valueExtractor === 'string'
    ? (item) => item.data[valueExtractor] || 0
    : valueExtractor;

  const aggFn = aggregator || ((values) => values.reduce((sum, v) => sum + v, 0));

  const groups = new Map();
  
  cellData.forEach(item => {
    const key = getKey(item);
    if (key == null) return;
    
    const value = getValue(item);
    if (value == null || isNaN(value)) return;

    if (!groups.has(key)) {
      groups.set(key, []);
    }
    groups.get(key).push(value);
  });

  // Aggregate each group
  const result = new Map();
  groups.forEach((values, key) => {
    result.set(key, aggFn(values));
  });

  return result;
}

/**
 * Extract multiple attributes from cellData
 * Useful for multi-attribute aggregation
 * @param {Array} cellData - Array of {data, weight, ...}
 * @param {Object} extractors - Object mapping attribute names to extractor functions or property names
 * @returns {Object} Object with extracted attributes aggregated (sum by default)
 * 
 * @example
 * extractAttributes(cellData, {
 *   total: (item) => item.weight,
 *   count: () => 1,
 *   avg: (item) => item.data.value,
 *   category: (item) => item.data.category
 * })
 */
function extractAttributes(cellData, extractors) {
  if (!cellData || cellData.length === 0) return {};

  const result = {};

  // Initialize result structure
  Object.keys(extractors).forEach(key => {
    const extractor = extractors[key];
    if (typeof extractor === 'function') {
      // For numeric extractors, sum by default
      result[key] = 0;
    } else {
      // For property names, collect values
      result[key] = [];
    }
  });

  // Extract values
  cellData.forEach(item => {
    Object.keys(extractors).forEach(key => {
      const extractor = extractors[key];
      let value;

      if (typeof extractor === 'function') {
        value = extractor(item);
      } else if (typeof extractor === 'string') {
        value = item.data[extractor];
      }

      if (value != null) {
        if (typeof result[key] === 'number') {
          // Only add if value is a number
          if (typeof value === 'number' && !isNaN(value)) {
            result[key] += value;
          } else {
            // Convert to array if we encounter a non-numeric value
            // Only include the current numeric value if it's not zero (initial state)
            result[key] = result[key] !== 0 ? [result[key]] : [];
            result[key].push(value);
          }
        } else if (Array.isArray(result[key])) {
          result[key].push(value);
        }
      }
    });
  });

  return result;
}

/**
 * Compute basic statistics from cellData values
 * Useful for uncertainty encoding and statistical glyphs
 * @param {Array} cellData - Array of {data, weight, ...}
 * @param {Function|string} valueExtractor - Function to extract value, or property name (default: weight)
 * @returns {Object} Statistics: {mean, std, min, max, count, sum}
 */
function computeStats(cellData, valueExtractor = null) {
  if (!cellData || cellData.length === 0) {
    return { mean: 0, std: 0, min: 0, max: 0, count: 0, sum: 0 };
  }

  const getValue = valueExtractor === null
    ? (item) => item.weight || 0
    : typeof valueExtractor === 'string'
    ? (item) => item.data[valueExtractor] || 0
    : valueExtractor;

  const values = cellData
    .map(getValue)
    .filter(v => v != null && !isNaN(v) && typeof v === 'number');

  if (values.length === 0) {
    return { mean: 0, std: 0, min: 0, max: 0, count: 0, sum: 0 };
  }

  let sum = 0;
  let min = Infinity;
  let max = -Infinity;
  for (const v of values) {
    sum += v;
    if (v < min) min = v;
    if (v > max) max = v;
  }
  const mean = sum / values.length;
  const variance = values.reduce((s, v) => s + Math.pow(v - mean, 2), 0) / values.length;
  const std = Math.sqrt(variance);

  return { mean, std, min, max, count: values.length, sum };
}

/**
 * Group cellData by time periods
 * Useful for temporal glyphs (time series, helix glyphs)
 * @param {Array} cellData - Array of {data, weight, ...}
 * @param {Function|string} timeExtractor - Function to extract time from data, or property name
 * @param {Function|string} valueExtractor - Function to extract value, or property name (default: weight)
 * @param {string} period - Time period: 'year', 'month', 'day', 'hour' (default: 'year')
 * @param {Function} aggregator - Aggregation function per period (default: sum)
 * @returns {Array} Array of {time, value} objects sorted by time
 */
function groupByTime(cellData, timeExtractor, valueExtractor = null, period = 'year', aggregator = null) {
  if (!cellData || cellData.length === 0) return [];

  const getTime = typeof timeExtractor === 'string'
    ? (item) => item.data[timeExtractor]
    : timeExtractor;

  const getValue = valueExtractor === null
    ? (item) => item.weight || 0
    : typeof valueExtractor === 'string'
    ? (item) => item.data[valueExtractor] || 0
    : valueExtractor;

  const aggFn = aggregator || ((values) => values.reduce((sum, v) => sum + v, 0));

  // Extract time period from date/time value
  const getPeriod = (timeValue) => {
    if (typeof timeValue === 'number') {
      // Assume it's a timestamp or year
      const date = new Date(timeValue);
      if (isNaN(date.getTime())) {
        // Not a valid date, assume it's a year
        return period === 'year' ? timeValue : null;
      }
      
      switch (period) {
        case 'year': return date.getFullYear();
        case 'month': return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
        case 'day': return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
        case 'hour': return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}-${String(date.getHours()).padStart(2, '0')}`;
        default: return timeValue;
      }
    }
    return timeValue;
  };

  const groups = new Map();

  cellData.forEach(item => {
    const timeValue = getTime(item);
    if (timeValue == null) return;

    const periodKey = getPeriod(timeValue);
    if (periodKey == null) return;

    const value = getValue(item);
    if (value == null || isNaN(value)) return;

    if (!groups.has(periodKey)) {
      groups.set(periodKey, []);
    }
    groups.get(periodKey).push(value);
  });

  // Aggregate and convert to array
  const result = Array.from(groups.entries())
    .map(([time, values]) => ({
      time: time,
      value: aggFn(values)
    }))
    .sort((a, b) => {
      // Sort by time value (handle both numbers and strings)
      if (typeof a.time === 'number' && typeof b.time === 'number') {
        return a.time - b.time;
      }
      return String(a.time).localeCompare(String(b.time));
    });

  return result;
}

/**
 * LegendDataExtractor.js
 * Utilities to extract legend-relevant data from grid aggregation and config
 */

class LegendDataExtractor {
  /**
   * Extract color scale information from config
   * @param {Object} config - ScreenGridLayerGL config
   * @param {Object} gridData - Aggregation result
   * @returns {Object} Color scale legend data
   */
  static extractColorScale(config, gridData) {
    if (!gridData || !gridData.grid) return null;

    const values = gridData.grid.filter(v => v > 0);
    if (values.length === 0) return null;

    const minValue = Math.min(...values);
    const maxValue = Math.max(...values);

    // Sample color scale at different points
    const steps = 5;
    const colorStops = [];
    for (let i = 0; i <= steps; i++) {
      const normVal = i / steps;
      const value = minValue + (maxValue - minValue) * normVal;
      const [r, g, b, a] = config.colorScale(normVal);
      colorStops.push({
        value,
        normalizedValue: normVal,
        color: `rgba(${r}, ${g}, ${b}, ${a / 255})`,
        rgba: [r, g, b, a]
      });
    }

    return {
      type: 'color-scale',
      minValue,
      maxValue,
      colorStops,
      unit: config.legendUnit || ''
    };
  }

  /**
   * Extract categorical data from cell data
   * Used for pie charts, bar charts, etc.
   * @param {Object} gridData - Aggregation result
   * @param {Function} categoryExtractor - Function to extract category from data point
   * @param {Function} valueExtractor - Function to extract value from data point
   * @returns {Object} Categorical legend data
   */
  static extractCategorical(gridData, categoryExtractor, valueExtractor) {
    if (!gridData || !gridData.cellData) return null;

    const categories = new Map();
    let totalCount = 0;

    // Aggregate across all cells
    for (const cell of gridData.cellData) {
      if (!cell || cell.length === 0) continue;

      for (const item of cell) {
        const category = categoryExtractor(item.data);
        const value = valueExtractor ? valueExtractor(item.data) : 1;

        if (category != null) {
          if (!categories.has(category)) {
            categories.set(category, { category, count: 0, totalValue: 0 });
          }
          const catData = categories.get(category);
          catData.count += 1;
          catData.totalValue += value;
          totalCount += 1;
        }
      }
    }

    if (categories.size === 0) return null;

    const items = Array.from(categories.values())
      .sort((a, b) => b.totalValue - a.totalValue);

    return {
      type: 'categorical',
      items,
      totalCount
    };
  }

  /**
   * Extract temporal/time series data
   * @param {Object} gridData - Aggregation result
   * @param {Function} timeExtractor - Function to extract time/year from data point
   * @param {Function} valueExtractor - Function to extract value from data point
   * @returns {Object} Temporal legend data
   */
  static extractTemporal(gridData, timeExtractor, valueExtractor) {
    if (!gridData || !gridData.cellData) return null;

    const timePoints = new Map();

    // Aggregate across all cells
    for (const cell of gridData.cellData) {
      if (!cell || cell.length === 0) continue;

      for (const item of cell) {
        const time = timeExtractor(item.data);
        const value = valueExtractor ? valueExtractor(item.data) : 1;

        if (time != null && !isNaN(time)) {
          if (!timePoints.has(time)) {
            timePoints.set(time, { time, count: 0, totalValue: 0 });
          }
          const timeData = timePoints.get(time);
          timeData.count += 1;
          timeData.totalValue += value;
        }
      }
    }

    if (timePoints.size === 0) return null;

    const items = Array.from(timePoints.values())
      .sort((a, b) => a.time - b.time);

    const times = items.map(d => d.time);
    const values = items.map(d => d.totalValue);

    return {
      type: 'temporal',
      items,
      minTime: Math.min(...times),
      maxTime: Math.max(...times),
      minValue: Math.min(...values),
      maxValue: Math.max(...values),
      timeRange: Math.max(...times) - Math.min(...times)
    };
  }

  /**
   * Extract size scale information
   * Used for scatter plots and size-encoded glyphs
   * @param {Object} gridData - Aggregation result
   * @param {Function} sizeExtractor - Function to extract size value from data point
   * @returns {Object} Size scale legend data
   */
  static extractSizeScale(gridData, sizeExtractor) {
    if (!gridData || !gridData.cellData) return null;

    const sizes = [];

    for (const cell of gridData.cellData) {
      if (!cell || cell.length === 0) continue;

      for (const item of cell) {
        const size = sizeExtractor(item.data);
        if (size != null && !isNaN(size) && size > 0) {
          sizes.push(size);
        }
      }
    }

    if (sizes.length === 0) return null;

    const minSize = Math.min(...sizes);
    const maxSize = Math.max(...sizes);

    return {
      type: 'size-scale',
      minSize,
      maxSize,
      sampleSizes: [minSize, minSize + (maxSize - minSize) * 0.5, maxSize]
    };
  }

  /**
   * Auto-detect legend type from config and gridData
   * @param {Object} config - ScreenGridLayerGL config
   * @param {Object} gridData - Aggregation result
   * @returns {string|null} Detected legend type
   */
  static detectLegendType(config, gridData) {
    // If custom glyph drawing function exists, try to infer from sample data
    if (config.onDrawCell && gridData && gridData.cellData) {
      // Sample a cell with data
      const sampleCell = gridData.cellData.find(cell => cell && cell.length > 0);
      if (sampleCell && sampleCell.length > 0) {
        const sampleData = sampleCell[0].data;
        
        // Check for temporal data (year, date, time fields)
        if (sampleData.year != null || sampleData.date != null || sampleData.time != null) {
          return 'temporal';
        }

        // Check for categorical data (string fields or limited numeric ranges)
        const keys = Object.keys(sampleData);
        const stringKeys = keys.filter(k => typeof sampleData[k] === 'string');
        if (stringKeys.length > 0) {
          return 'categorical';
        }
      }
    }

    // Default to color scale if no glyphs enabled
    if (!config.enableGlyphs) {
      return 'color-scale';
    }

    return 'color-scale'; // Default fallback
  }
}

/**
 * LegendRenderers.js
 * HTML renderers for different legend types
 */

class LegendRenderers {
  /**
   * Render a color scale legend
   * @param {HTMLElement} container - Container element
   * @param {Object} data - Legend data from LegendDataExtractor
   * @param {Object} options - Rendering options
   */
  static renderColorScale(container, data, options = {}) {
    const {
      title = 'Value',
      showMinMax = true,
      orientation = 'vertical',
      height = orientation === 'vertical' ? 200 : 30,
      width = orientation === 'vertical' ? 20 : 200
    } = options;

    container.innerHTML = '';

    const titleEl = document.createElement('div');
    titleEl.className = 'glyph-legend-title';
    titleEl.textContent = title;
    container.appendChild(titleEl);

    const scaleContainer = document.createElement('div');
    scaleContainer.className = 'glyph-legend-scale';
    scaleContainer.style.display = 'flex';
    scaleContainer.style.flexDirection = orientation === 'vertical' ? 'column-reverse' : 'row';
    scaleContainer.style.height = orientation === 'vertical' ? `${height}px` : 'auto';
    scaleContainer.style.width = orientation === 'vertical' ? `${width}px` : `${width}px`;
    scaleContainer.style.margin = '8px 0';

    // Create gradient stops
    data.colorStops.forEach((stop, i) => {
      const stopEl = document.createElement('div');
      stopEl.className = 'glyph-legend-stop';
      stopEl.style.backgroundColor = stop.color;
      stopEl.style.flex = '1';
      stopEl.style.minHeight = orientation === 'vertical' ? '1px' : '100%';
      stopEl.style.minWidth = orientation === 'horizontal' ? '1px' : '100%';
      stopEl.title = `${stop.value.toFixed(2)}${data.unit ? ' ' + data.unit : ''}`;
      scaleContainer.appendChild(stopEl);
    });

    container.appendChild(scaleContainer);

    if (showMinMax) {
      const labelsContainer = document.createElement('div');
      labelsContainer.className = 'glyph-legend-labels';
      labelsContainer.style.display = 'flex';
      labelsContainer.style.justifyContent = 'space-between';
      labelsContainer.style.fontSize = '11px';
      labelsContainer.style.color = '#666';
      labelsContainer.style.marginTop = '4px';

      const minLabel = document.createElement('span');
      minLabel.textContent = `${data.minValue.toFixed(1)}${data.unit ? ' ' + data.unit : ''}`;
      labelsContainer.appendChild(minLabel);

      const maxLabel = document.createElement('span');
      maxLabel.textContent = `${data.maxValue.toFixed(1)}${data.unit ? ' ' + data.unit : ''}`;
      labelsContainer.appendChild(maxLabel);

      container.appendChild(labelsContainer);
    }
  }

  /**
   * Render a categorical legend (for pie charts, bar charts, etc.)
   * @param {HTMLElement} container - Container element
   * @param {Object} data - Legend data from LegendDataExtractor
   * @param {Object} options - Rendering options
   */
  static renderCategorical(container, data, options = {}) {
    const {
      title = 'Categories',
      colors = ['#ff6b6b', '#4ecdc4', '#45b7d1', '#f9ca24', '#6c5ce7', '#a29bfe'],
      showCounts = true,
      maxItems = 10
    } = options;

    container.innerHTML = '';

    const titleEl = document.createElement('div');
    titleEl.className = 'glyph-legend-title';
    titleEl.textContent = title;
    container.appendChild(titleEl);

    const itemsContainer = document.createElement('div');
    itemsContainer.className = 'glyph-legend-items';

    const itemsToShow = data.items.slice(0, maxItems);
    itemsToShow.forEach((item, i) => {
      const itemEl = document.createElement('div');
      itemEl.className = 'glyph-legend-item';
      itemEl.style.display = 'flex';
      itemEl.style.alignItems = 'center';
      itemEl.style.marginBottom = '6px';

      const colorBox = document.createElement('div');
      colorBox.className = 'glyph-legend-color-box';
      colorBox.style.width = '16px';
      colorBox.style.height = '16px';
      colorBox.style.backgroundColor = colors[i % colors.length];
      colorBox.style.marginRight = '8px';
      colorBox.style.borderRadius = '2px';
      itemEl.appendChild(colorBox);

      const label = document.createElement('span');
      label.className = 'glyph-legend-label';
      label.style.flex = '1';
      label.style.fontSize = '12px';
      label.textContent = item.category;
      itemEl.appendChild(label);

      if (showCounts) {
        const count = document.createElement('span');
        count.className = 'glyph-legend-count';
        count.style.fontSize = '11px';
        count.style.color = '#999';
        count.style.marginLeft = '8px';
        count.textContent = `(${item.count})`;
        itemEl.appendChild(count);
      }

      itemsContainer.appendChild(itemEl);
    });

    if (data.items.length > maxItems) {
      const moreEl = document.createElement('div');
      moreEl.className = 'glyph-legend-more';
      moreEl.style.fontSize = '11px';
      moreEl.style.color = '#999';
      moreEl.style.fontStyle = 'italic';
      moreEl.textContent = `... and ${data.items.length - maxItems} more`;
      itemsContainer.appendChild(moreEl);
    }

    container.appendChild(itemsContainer);
  }

  /**
   * Render a temporal/time series legend
   * @param {HTMLElement} container - Container element
   * @param {Object} data - Legend data from LegendDataExtractor
   * @param {Object} options - Rendering options
   */
  static renderTemporal(container, data, options = {}) {
    const {
      title = 'Time Range',
      timeFormat = (t) => t.toString(),
      showRange = true,
      showSamplePoints = true
    } = options;

    container.innerHTML = '';

    const titleEl = document.createElement('div');
    titleEl.className = 'glyph-legend-title';
    titleEl.textContent = title;
    container.appendChild(titleEl);

    if (showRange) {
      const rangeEl = document.createElement('div');
      rangeEl.className = 'glyph-legend-range';
      rangeEl.style.fontSize = '12px';
      rangeEl.style.color = '#666';
      rangeEl.style.marginTop = '8px';
      rangeEl.textContent = `${timeFormat(data.minTime)} - ${timeFormat(data.maxTime)}`;
      container.appendChild(rangeEl);
    }

    if (showSamplePoints && data.items.length > 0) {
      const sampleContainer = document.createElement('div');
      sampleContainer.className = 'glyph-legend-sample';
      sampleContainer.style.marginTop = '12px';
      sampleContainer.style.fontSize = '11px';

      // Show min, mid, max sample points
      const samples = [
        data.items[0],
        data.items[Math.floor(data.items.length / 2)],
        data.items[data.items.length - 1]
      ].filter((item, i, arr) => {
        // Remove duplicates
        return i === 0 || item.time !== arr[i - 1].time;
      });

      samples.forEach((item, i) => {
        const sampleEl = document.createElement('div');
        sampleEl.style.display = 'flex';
        sampleEl.style.justifyContent = 'space-between';
        sampleEl.style.marginBottom = '4px';

        const timeLabel = document.createElement('span');
        timeLabel.textContent = timeFormat(item.time);
        sampleEl.appendChild(timeLabel);

        const valueLabel = document.createElement('span');
        valueLabel.style.color = '#999';
        valueLabel.textContent = `${item.totalValue.toFixed(1)}`;
        sampleEl.appendChild(valueLabel);

        sampleContainer.appendChild(sampleEl);
      });

      container.appendChild(sampleContainer);
    }
  }

  /**
   * Render a size scale legend
   * @param {HTMLElement} container - Container element
   * @param {Object} data - Legend data from LegendDataExtractor
   * @param {Object} options - Rendering options
   */
  static renderSizeScale(container, data, options = {}) {
    const {
      title = 'Size',
      maxRadius = 30,
      showLabels = true
    } = options;

    container.innerHTML = '';

    const titleEl = document.createElement('div');
    titleEl.className = 'glyph-legend-title';
    titleEl.textContent = title;
    container.appendChild(titleEl);

    const scaleContainer = document.createElement('div');
    scaleContainer.className = 'glyph-legend-size-scale';
    scaleContainer.style.display = 'flex';
    scaleContainer.style.flexDirection = 'column';
    scaleContainer.style.alignItems = 'center';
    scaleContainer.style.marginTop = '12px';
    scaleContainer.style.gap = '8px';

    data.sampleSizes.forEach((size, i) => {
      const itemContainer = document.createElement('div');
      itemContainer.style.display = 'flex';
      itemContainer.style.alignItems = 'center';
      itemContainer.style.gap = '12px';

      const radius = (size / data.maxSize) * maxRadius;
      const circle = document.createElement('div');
      circle.style.width = `${radius * 2}px`;
      circle.style.height = `${radius * 2}px`;
      circle.style.borderRadius = '50%';
      circle.style.backgroundColor = 'rgba(52, 152, 219, 0.6)';
      circle.style.border = '2px solid #3498db';
      itemContainer.appendChild(circle);

      if (showLabels) {
        const label = document.createElement('span');
        label.style.fontSize = '11px';
        label.style.color = '#666';
        label.textContent = size.toFixed(1);
        itemContainer.appendChild(label);
      }

      scaleContainer.appendChild(itemContainer);
    });

    container.appendChild(scaleContainer);
  }

  /**
   * Render a multi-dimensional legend (combining multiple encodings)
   * @param {HTMLElement} container - Container element
   * @param {Array} legendDataArray - Array of legend data objects
   * @param {Object} options - Rendering options
   */
  static renderMultiDimensional(container, legendDataArray, options = {}) {
    const { title = 'Legend' } = options;

    container.innerHTML = '';

    if (title) {
      const titleEl = document.createElement('div');
      titleEl.className = 'glyph-legend-title';
      titleEl.textContent = title;
      titleEl.style.marginBottom = '12px';
      container.appendChild(titleEl);
    }

    legendDataArray.forEach((legendData, i) => {
      const section = document.createElement('div');
      section.className = 'glyph-legend-section';
      section.style.marginBottom = i < legendDataArray.length - 1 ? '16px' : '0';

      switch (legendData.type) {
        case 'color-scale':
          LegendRenderers.renderColorScale(section, legendData, options.colorScaleOptions || {});
          break;
        case 'categorical':
          LegendRenderers.renderCategorical(section, legendData, options.categoricalOptions || {});
          break;
        case 'temporal':
          LegendRenderers.renderTemporal(section, legendData, options.temporalOptions || {});
          break;
        case 'size-scale':
          LegendRenderers.renderSizeScale(section, legendData, options.sizeScaleOptions || {});
          break;
      }

      container.appendChild(section);
    });
  }
}

/**
 * Legend.js
 * Main Legend class for rendering data-driven legends
 */


class Legend {
  /**
   * Create a new Legend instance
   * @param {Object} options - Configuration options
   * @param {ScreenGridLayerGL} options.layer - ScreenGridLayerGL instance to connect to
   * @param {string} options.type - Legend type: 'color-scale', 'categorical', 'temporal', 'size-scale', 'auto', 'multi'
   * @param {string} options.position - Position: 'top-left', 'top-right', 'bottom-left', 'bottom-right'
   * @param {string} options.title - Legend title
   * @param {HTMLElement} options.container - Custom container element (optional)
   * @param {Object} options.renderOptions - Options passed to renderers
   * @param {Function} options.categoryExtractor - Function to extract category from data (for categorical)
   * @param {Function} options.valueExtractor - Function to extract value from data
   * @param {Function} options.timeExtractor - Function to extract time/year from data (for temporal)
   * @param {Function} options.sizeExtractor - Function to extract size from data (for size-scale)
   */
  constructor(options = {}) {
    this.layer = options.layer;
    this.type = options.type || 'auto';
    this.position = options.position || 'bottom-right';
    this.title = options.title || 'Legend';
    this.container = options.container || null;
    this.renderOptions = options.renderOptions || {};
    this.categoryExtractor = options.categoryExtractor;
    this.valueExtractor = options.valueExtractor;
    this.timeExtractor = options.timeExtractor;
    this.sizeExtractor = options.sizeExtractor;

    // Internal state
    this.element = null;
    this.gridData = null;
    this.config = null;

    // Bind to layer's onAggregate callback
    if (this.layer) {
      this._attachToLayer();
    }

    // Create DOM element
    this._createElement();
  }

  /**
   * Attach to layer's aggregation callback
   * @private
   */
  _attachToLayer() {
    if (!this.layer) return;

    const originalOnAggregate = this.layer.config?.onAggregate;

    // Wrap the onAggregate callback
    const wrappedCallback = (gridData) => {
      // Call original callback if it exists
      if (originalOnAggregate) {
        originalOnAggregate(gridData);
      }

      // Update legend with current config
      if (this.layer && this.layer.config) {
        this.update(gridData, this.layer.config);
      }
    };

    // Update the layer's config
    if (this.layer.config) {
      this.layer.config.onAggregate = wrappedCallback;
    } else {
      // If config not ready, wait for it
      setTimeout(() => {
        if (this.layer && this.layer.config) {
          this.layer.config.onAggregate = wrappedCallback;
        }
      }, 100);
    }

    // Also try to get initial data if available
    if (this.layer.gridData && this.layer.config) {
      this.update(this.layer.gridData, this.layer.config);
    }
  }

  /**
   * Create the legend DOM element
   * @private
   */
  _createElement() {
    if (this.container) {
      // Use provided container
      this.element = this.container;
    } else {
      // Create new element
      this.element = document.createElement('div');
      this.element.className = 'glyph-legend';
      this.element.style.cssText = `
        position: absolute;
        background: white;
        border-radius: 4px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        padding: 12px;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        font-size: 12px;
        z-index: 1000;
        max-width: 250px;
        pointer-events: none;
      `;

      // Position the element
      this._applyPosition();

      // Add to map container or body
      if (this.layer && this.layer.map) {
        this.layer.map.getContainer().appendChild(this.element);
      } else {
        document.body.appendChild(this.element);
      }
    }

    // Add title styling
    const style = document.createElement('style');
    style.textContent = `
      .glyph-legend-title {
        font-weight: 600;
        font-size: 13px;
        color: #333;
        margin-bottom: 8px;
      }
      .glyph-legend-scale {
        border-radius: 2px;
        overflow: hidden;
      }
      .glyph-legend-stop {
        cursor: help;
      }
      .glyph-legend-item {
        cursor: default;
      }
    `;
    if (!document.getElementById('glyph-legend-styles')) {
      style.id = 'glyph-legend-styles';
      document.head.appendChild(style);
    }
  }

  /**
   * Apply positioning to legend element
   * @private
   */
  _applyPosition() {
    if (!this.element || this.container) return;

    const positions = {
      'top-left': { top: '10px', left: '10px', bottom: 'auto', right: 'auto' },
      'top-right': { top: '10px', right: '10px', bottom: 'auto', left: 'auto' },
      'bottom-left': { bottom: '10px', left: '10px', top: 'auto', right: 'auto' },
      'bottom-right': { bottom: '10px', right: '10px', top: 'auto', left: 'auto' }
    };

    const pos = positions[this.position] || positions['bottom-right'];
    Object.assign(this.element.style, pos);
  }

  /**
   * Update legend with new data
   * @param {Object} gridData - Aggregation result from ScreenGridLayerGL
   * @param {Object} config - ScreenGridLayerGL config
   */
  update(gridData, config) {
    if (!gridData || !this.element) return;

    this.gridData = gridData;
    this.config = config;

    // If a glyph plugin is registered and exposes a legend, prefer it.
    if (this.layer && this.layer.config && this.layer.config.glyph) {
      try {
        const plugin = GlyphRegistry.get(this.layer.config.glyph);
        if (plugin && typeof plugin.getLegend === 'function') {
          const pluginLegend = plugin.getLegend(gridData, this.layer.config, { layer: this.layer });
          if (pluginLegend) {
            // pluginLegend may be an array of legend sections or a single legend object
            if (Array.isArray(pluginLegend)) {
              LegendRenderers.renderMultiDimensional(this.element, pluginLegend, { title: this.title, ...this.renderOptions });
            } else if (pluginLegend.type) {
              // dispatch by type
              switch (pluginLegend.type) {
                case 'color-scale':
                  LegendRenderers.renderColorScale(this.element, pluginLegend, { title: this.title, ...this.renderOptions });
                  break;
                case 'categorical':
                  LegendRenderers.renderCategorical(this.element, pluginLegend, { title: this.title, ...this.renderOptions });
                  break;
                case 'temporal':
                  LegendRenderers.renderTemporal(this.element, pluginLegend, { title: this.title, ...this.renderOptions });
                  break;
                case 'size-scale':
                  LegendRenderers.renderSizeScale(this.element, pluginLegend, { title: this.title, ...this.renderOptions });
                  break;
                default:
                  // If unknown, try multi renderer with single section
                  LegendRenderers.renderMultiDimensional(this.element, [pluginLegend], { title: this.title, ...this.renderOptions });
              }
            } else if (typeof pluginLegend === 'string') {
              // Allow plugin to return HTML snippet
              this.element.innerHTML = pluginLegend;
            } else {
              // Fallback: try to stringify
              this.element.innerHTML = `<div class="glyph-legend-title">${this.title}</div><pre>${JSON.stringify(pluginLegend, null, 2)}</pre>`;
            }

            return; // plugin provided legend rendered — exit
          }
        }
      } catch (e) {
        Logger.error('Legend: plugin.getLegend threw an error:', e);
      }
    }

    // Determine legend type
    let legendType = this.type;
    if (legendType === 'auto') {
      legendType = LegendDataExtractor.detectLegendType(config, gridData);
    }

    // Extract legend data
    let legendData = null;

    switch (legendType) {
      case 'color-scale':
        legendData = LegendDataExtractor.extractColorScale(config, gridData);
        if (legendData) {
          LegendRenderers.renderColorScale(this.element, legendData, {
            title: this.title,
            ...this.renderOptions
          });
        }
        break;

      case 'categorical':
        if (!this.categoryExtractor) {
          Logger.warn('Legend: categoryExtractor required for categorical legend');
          return;
        }
        legendData = LegendDataExtractor.extractCategorical(
          gridData,
          this.categoryExtractor,
          this.valueExtractor
        );
        if (legendData) {
          LegendRenderers.renderCategorical(this.element, legendData, {
            title: this.title,
            ...this.renderOptions
          });
        }
        break;

      case 'temporal':
        if (!this.timeExtractor) {
          Logger.warn('Legend: timeExtractor required for temporal legend');
          return;
        }
        legendData = LegendDataExtractor.extractTemporal(
          gridData,
          this.timeExtractor,
          this.valueExtractor
        );
        if (legendData) {
          LegendRenderers.renderTemporal(this.element, legendData, {
            title: this.title,
            ...this.renderOptions
          });
        }
        break;

      case 'size-scale':
        if (!this.sizeExtractor) {
          Logger.warn('Legend: sizeExtractor required for size-scale legend');
          return;
        }
        legendData = LegendDataExtractor.extractSizeScale(gridData, this.sizeExtractor);
        if (legendData) {
          LegendRenderers.renderSizeScale(this.element, legendData, {
            title: this.title,
            ...this.renderOptions
          });
        }
        break;

      case 'multi':
        // Multi-dimensional legend - extract multiple types
        const legendDataArray = [];
        
        // Always include color scale if available
        const colorData = LegendDataExtractor.extractColorScale(config, gridData);
        if (colorData) legendDataArray.push(colorData);

        // Add other types if extractors provided
        if (this.categoryExtractor) {
          const catData = LegendDataExtractor.extractCategorical(
            gridData,
            this.categoryExtractor,
            this.valueExtractor
          );
          if (catData) legendDataArray.push(catData);
        }

        if (this.timeExtractor) {
          const tempData = LegendDataExtractor.extractTemporal(
            gridData,
            this.timeExtractor,
            this.valueExtractor
          );
          if (tempData) legendDataArray.push(tempData);
        }

        if (legendDataArray.length > 0) {
          LegendRenderers.renderMultiDimensional(this.element, legendDataArray, {
            title: this.title,
            ...this.renderOptions
          });
        }
        break;

      default:
        Logger.warn(`Legend: Unknown legend type: ${legendType}`);
    }
  }

  /**
   * Show the legend
   */
  show() {
    if (this.element) {
      this.element.style.display = 'block';
    }
  }

  /**
   * Hide the legend
   */
  hide() {
    if (this.element) {
      this.element.style.display = 'none';
    }
  }

  /**
   * Remove the legend from DOM
   */
  remove() {
    if (this.element && this.element.parentNode) {
      this.element.parentNode.removeChild(this.element);
    }
    this.element = null;
  }

  /**
   * Update legend position
   * @param {string} position - New position
   */
  setPosition(position) {
    this.position = position;
    this._applyPosition();
  }

  /**
   * Update legend title
   * @param {string} title - New title
   */
  setTitle(title) {
    this.title = title;
    if (this.gridData && this.config) {
      this.update(this.gridData, this.config);
    }
  }
}

export { AggregationFunctionRegistry, AggregationFunctions, AggregationModeRegistry, Aggregator, CanvasManager, CellQueryEngine, ConfigManager, EventBinder, EventHandlers, GeometryUtils, GlyphRegistry, GlyphUtilities, Legend, LegendDataExtractor, LegendRenderers, Logger, NormalizationFunctionRegistry, NormalizationFunctions, PlacementEngine, PlacementStrategyRegistry, PlacementValidator, Projector, Renderer, SPEC_VERSION, ScreenGridLayerGL, ScreenGridMode, ScreenHexMode, SemanticCellSummarizer, compileDerivedMeasure, compileSpec, computeStats, extractAttributes, groupBy, groupByTime, resolveParameters, setDebug, validateAssistantProposal, validateSpec };
//# sourceMappingURL=screengrid.mjs.map
