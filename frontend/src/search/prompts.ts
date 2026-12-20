// Ordered to onboard visitors quickly: most start typing after two or three
// prompts, so the first few do most of the work and should show the range of
// the index.
const PROMPTS = [
  'how to build a moon colony', // a playful hook; ambitious, plain-language queries work
  'creative writing project for classics majors', // humanities right away; project-style
  '"neural network" audio', // quotes keep the phrase whole: unquoted, studies of hearing in the brain crowd the neural network audio classifier
  'dravet syndrome', // a specific medical term
  'chad mirkin lab', // searching by person or lab
  'research interviewing doctors', // describes a method, not a topic
  'spectral geometry', // a math term
  'biology in extreme environments', // a topic described in plain words
  'music research using old recordings', // the arts; finds Mahler's piano rolls without the word "recording"
  'regional pig latin', // whimsy in the middle
  'llm-accelerated biology research', // AI crossover
  'photinus carolinus', // a species name
  'astronomy research i can do with public data', // "i can do" leads into REST
]
// After a full pass through PROMPTS, rest on this for a while before the next,
// or for good where the prompts run only once.
export const REST = 'your idea here'
export const ROTATION = [...PROMPTS, REST]
export const PROMPT_MS = 3500 // matches the .prompt animation
export const REST_MS = 12000 // matches the .prompt.rest animation
