import React from 'react';

/**
 * Academic Department Definitions
 */
export const DEPARTMENTS = {
  CA: {
    code: 'CA',
    name: 'Department of Computer Applications',
    shortName: 'Computer Applications',
    expectedSections: 16,
    color: 'blue'
  },
  CS: {
    code: 'CS',
    name: 'Department of Computer Science',
    shortName: 'Computer Science',
    expectedSections: 6,
    color: 'cyan'
  }
};

/**
 * Programs Hierarchy
 */
export const PROGRAMS = [
  // Department of Computer Applications (4 Programs, 16 Sections)
  {
    code: 'MCA_CA',
    name: 'MCA – Computer Application',
    deptCode: 'CA',
    expectedSections: 7,
    match: (name = '', prog = '') => prog === 'MCA_CA' || (/MCA.*CA/i.test(name) && !/GenAI/i.test(name))
  },
  {
    code: 'MCA_GENAI',
    name: 'MCA – Computer Application with Gen AI',
    deptCode: 'CA',
    expectedSections: 3,
    match: (name = '', prog = '') => prog === 'MCA_GENAI' || (/MCA.*GenAI/i.test(name))
  },
  {
    code: 'BCA_CA',
    name: 'BCA – Computer Application',
    deptCode: 'CA',
    expectedSections: 3,
    match: (name = '', prog = '') => prog === 'BCA_CA' || (/BCA.*CA/i.test(name) && !/GenAI/i.test(name))
  },
  {
    code: 'BCA_GENAI',
    name: 'BCA – Computer Application with Gen AI',
    deptCode: 'CA',
    expectedSections: 3,
    match: (name = '', prog = '') => prog === 'BCA_GENAI' || (/BCA.*GenAI/i.test(name))
  },
  // Department of Computer Science (2 Programs, 6 Sections)
  {
    code: 'MSC_CS',
    name: 'M.Sc – Computer Science',
    deptCode: 'CS',
    expectedSections: 3,
    match: (name = '', prog = '') => prog === 'MSC_CS' || (/M\.?Sc.*CS/i.test(name))
  },
  {
    code: 'MSC_AIDS',
    name: 'M.Sc – AIDS',
    deptCode: 'CS',
    expectedSections: 3,
    match: (name = '', prog = '') => prog === 'MSC_AIDS' || (/M\.?Sc.*AIDS/i.test(name))
  }
];

/**
 * Classify a section into its department and academic program
 */
export const categorizeSection = (section) => {
  if (!section) {
    return {
      deptCode: 'CA',
      deptName: DEPARTMENTS.CA.name,
      progCode: 'MCA_CA',
      progName: 'MCA – Computer Application'
    };
  }

  const p = (section.program || section.program_code || '').toUpperCase();
  const n = (section.name || '').toUpperCase();

  for (const prog of PROGRAMS) {
    if (prog.match(n, p)) {
      return {
        deptCode: prog.deptCode,
        deptName: DEPARTMENTS[prog.deptCode].name,
        progCode: prog.code,
        progName: prog.name
      };
    }
  }

  // Fallback heuristics
  if (n.includes('M.SC') || n.includes('MSC') || p.includes('CS') || p.includes('AIDS')) {
    return {
      deptCode: 'CS',
      deptName: DEPARTMENTS.CS.name,
      progCode: 'MSC_CS',
      progName: 'M.Sc – Computer Science'
    };
  }

  return {
    deptCode: 'CA',
    deptName: DEPARTMENTS.CA.name,
    progCode: 'MCA_CA',
    progName: 'MCA – Computer Application'
  };
};

/**
 * Group and sort sections strictly by Department -> Program -> Section letter
 */
export const groupSections = (sections = []) => {
  const caSections = [];
  const csSections = [];

  sections.forEach(s => {
    const cat = categorizeSection(s);
    const enriched = { ...s, _cat: cat };
    if (cat.deptCode === 'CS') {
      csSections.push(enriched);
    } else {
      caSections.push(enriched);
    }
  });

  // Sort logically: by program index in PROGRAMS, then natural section name (A, B, C...)
  const programOrder = PROGRAMS.reduce((acc, p, idx) => {
    acc[p.code] = idx;
    return acc;
  }, {});

  const sortFn = (a, b) => {
    const orderA = programOrder[a._cat.progCode] ?? 99;
    const orderB = programOrder[b._cat.progCode] ?? 99;
    if (orderA !== orderB) return orderA - orderB;
    return (a.name || '').localeCompare(b.name || '');
  };

  caSections.sort(sortFn);
  csSections.sort(sortFn);

  return {
    CA: caSections,
    CS: csSections,
    allGrouped: [...caSections, ...csSections]
  };
};

/**
 * Renders JSX <optgroup> options for a <select> dropdown,
 * ensuring sections are clearly separated by department with zero mingling.
 */
export const renderGroupedSectionOptions = (sections = [], activeDept = 'ALL', formatOption = null) => {
  const { CA, CS } = groupSections(sections);

  const defaultFormat = (s) => `${s.name} (Semester ${s.semester})`;
  const labelFn = formatOption || defaultFormat;

  if (activeDept === 'CA') {
    if (CA.length === 0) return null;
    return (
      <optgroup label={`📂 Department of Computer Applications (${CA.length} Sections)`}>
        {CA.map(s => (
          <option key={s.id} value={s.id}>{labelFn(s)}</option>
        ))}
      </optgroup>
    );
  }

  if (activeDept === 'CS') {
    if (CS.length === 0) return null;
    return (
      <optgroup label={`📂 Department of Computer Science (${CS.length} Sections)`}>
        {CS.map(s => (
          <option key={s.id} value={s.id}>{labelFn(s)}</option>
        ))}
      </optgroup>
    );
  }

  // ALL: Separated into two distinct Department optgroups (only when populated)
  return (
    <>
      {CA.length > 0 && (
        <optgroup label={`📂 Department of Computer Applications (${CA.length} Sections)`}>
          {CA.map(s => (
            <option key={s.id} value={s.id}>{labelFn(s)}</option>
          ))}
        </optgroup>
      )}
      {CS.length > 0 && (
        <optgroup label={`📂 Department of Computer Science (${CS.length} Sections)`}>
          {CS.map(s => (
            <option key={s.id} value={s.id}>{labelFn(s)}</option>
          ))}
        </optgroup>
      )}
    </>
  );
};
